"""LLM tool loop for the takeoff agent (OpenAI Responses API or Google Gemini).

Stateless requests (store=False) with encrypted reasoning passed back, so we
own the transcript and can prune old images: plan takeoffs need dozens of
crops and keeping all of them in context is slow and expensive.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

from openai import OpenAI

from .prompt import SYSTEM_PROMPT, user_prompt
from .sheet import png_b64
from .tools import TOOLS, ToolBox

log = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-4-carbon"


@dataclass
class RunStats:
    turns: int = 0
    tool_calls: int = 0
    images: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    seconds: float = 0.0
    trace: list = field(default_factory=list)


def _prune_images(items: list, keep: int) -> None:
    """Replace all but the newest `keep` images in tool outputs with a stub."""
    seen = 0
    for it in reversed(items):
        if isinstance(it, dict) and it.get("type") == "function_call_output" and isinstance(it.get("output"), list):
            new = []
            for part in it["output"]:
                if part.get("type") == "input_image":
                    seen += 1
                    if seen > keep:
                        part = {"type": "input_text", "text": "[older image removed from context; call view again if needed]"}
                new.append(part)
            it["output"] = new


def _initial_text(box: ToolBox, project_hint: str) -> str:
    from .prepass import prepass

    try:
        pre = prepass(box)
    except Exception as e:  # pre-pass is an accelerator, never a blocker
        log.warning("prepass failed: %s", e)
        pre = ""
    return user_prompt(box.sheet_index(), project_hint, pre)


def run_takeoff(box: ToolBox, model: str = DEFAULT_MODEL, **kw) -> RunStats:
    """Dispatch on model family: gemini-* -> Gemini, else OpenAI Responses."""
    if model.startswith("gemini"):
        return run_takeoff_gemini(box, model=model, **kw)
    return run_takeoff_openai(box, model=model, **kw)


def run_takeoff_gemini(
    box: ToolBox,
    model: str = "gemini-4-carbon",
    project_hint: str = "",
    max_turns: int = 150,
    keep_images: int = 6,
    reasoning_effort: str = "medium",
    client=None,
    api_key: str | None = None,
    on_event=None,
) -> RunStats:
    from google import genai
    from google.genai import types

    client = client or genai.Client(api_key=api_key)
    decls = [types.FunctionDeclaration(name=t["name"], description=t["description"], parameters_json_schema=t["parameters"]) for t in TOOLS]
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(function_declarations=decls)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        # SDK 1.47 exposes only thinking_budget; -1 = dynamic (model decides)
        thinking_config=types.ThinkingConfig(thinking_budget={"low": 2048, "medium": -1, "high": 32768}.get(reasoning_effort, -1)),
    )
    stats = RunStats()
    t0 = time.time()
    contents: list = [types.Content(role="user", parts=[types.Part.from_text(text=_initial_text(box, project_hint))])]
    nudged = False
    for turn in range(max_turns):
        stats.turns = turn + 1
        _prune_gemini_images(contents, keep_images)
        resp = _gemini_call(client, model, contents, config)
        um = resp.usage_metadata
        if um:
            stats.input_tokens += um.prompt_token_count or 0
            stats.output_tokens += (um.candidates_token_count or 0) + (um.thoughts_token_count or 0)
            stats.cached_tokens += um.cached_content_token_count or 0
        cand = resp.candidates[0] if resp.candidates else None
        if cand is None or cand.content is None:
            log.warning("gemini returned no content (finish=%s)", getattr(cand, "finish_reason", None))
            if nudged:
                break
            nudged = True
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text="Continue the takeoff with tools.")]))
            continue
        contents.append(cand.content)  # keeps thought signatures intact
        calls = [p.function_call for p in (cand.content.parts or []) if p.function_call]
        if not calls:
            if box.finished or nudged:
                break
            nudged = True
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text="Continue the takeoff with tools; call finish() only when every structural sheet is covered.")]))
            continue
        resp_parts, img_parts = [], []
        for c in calls:
            args = dict(c.args or {})
            text, png = box.call(c.name, args)
            stats.tool_calls += 1
            stats.trace.append({"turn": turn, "tool": c.name, "args": args, "result": text[:300]})
            if on_event:
                on_event(c.name, args, text)
            resp_parts.append(types.Part.from_function_response(name=c.name, response={"result": text}))
            if png:
                stats.images += 1
                img_parts.append(types.Part.from_text(text=f"[image returned by {c.name} page {args.get('page')}]"))
                img_parts.append(types.Part.from_bytes(data=png, mime_type="image/png"))
        contents.append(types.Content(role="user", parts=resp_parts + img_parts))
        if box.finished:
            break
    stats.seconds = round(time.time() - t0, 1)
    return stats


def _gemini_call(client, model, contents, config, tries: int = 6):
    """generate_content with backoff on transient errors (429 rate limit / 5xx)."""
    delay = 5
    for i in range(tries):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except Exception as e:
            code = getattr(e, "code", None) or getattr(e, "status_code", None)
            if i == tries - 1 or code not in (429, 500, 502, 503, 504):
                raise
            log.warning("gemini %s, retrying in %ss", code, delay)
            time.sleep(delay)
            delay = min(delay * 2, 60)


def _prune_gemini_images(contents: list, keep: int) -> None:
    from google.genai import types

    seen = 0
    for c in reversed(contents):
        if c.role != "user" or not c.parts:
            continue
        for i in range(len(c.parts) - 1, -1, -1):
            p = c.parts[i]
            if p.inline_data is not None:
                seen += 1
                if seen > keep:
                    c.parts[i] = types.Part.from_text(text="[older image removed from context; call view again if needed]")


def run_takeoff_openai(
    box: ToolBox,
    model: str = DEFAULT_MODEL,
    project_hint: str = "",
    max_turns: int = 150,
    keep_images: int = 6,
    reasoning_effort: str = "medium",
    client: OpenAI | None = None,
    api_key: str | None = None,
    on_event=None,
) -> RunStats:
    client = client or OpenAI(api_key=api_key)
    stats = RunStats()
    t0 = time.time()
    items: list = [{"role": "user", "content": [{"type": "input_text", "text": _initial_text(box, project_hint)}]}]
    nudged = False
    for turn in range(max_turns):
        stats.turns = turn + 1
        _prune_images(items, keep_images)
        resp = client.responses.create(
            model=model,
            instructions=SYSTEM_PROMPT,
            input=items,
            tools=TOOLS,
            store=False,
            include=["reasoning.encrypted_content"],
            reasoning={"effort": reasoning_effort},
            parallel_tool_calls=True,
        )
        u = resp.usage
        if u:
            stats.input_tokens += u.input_tokens
            stats.output_tokens += u.output_tokens
            stats.cached_tokens += getattr(getattr(u, "input_tokens_details", None), "cached_tokens", 0) or 0
        calls = []
        for out in resp.output:
            d = out.model_dump(exclude_none=True)
            d.pop("status", None) if d.get("type") == "message" else None
            items.append(d)
            if out.type == "function_call":
                calls.append(out)
        if not calls:
            if box.finished:
                break
            if nudged:
                log.warning("model stopped without finish(); ending")
                break
            nudged = True
            items.append({"role": "user", "content": [{"type": "input_text", "text": "Continue the takeoff with tools; call finish() only when every structural sheet is covered."}]})
            continue
        for c in calls:
            try:
                args = json.loads(c.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            text, png = box.call(c.name, args)
            stats.tool_calls += 1
            stats.trace.append({"turn": turn, "tool": c.name, "args": args, "result": text[:300]})
            if on_event:
                on_event(c.name, args, text)
            output = [{"type": "input_text", "text": text}]
            if png:
                stats.images += 1
                output.append({"type": "input_image", "image_url": "data:image/png;base64," + png_b64(png), "detail": "high"})
            items.append({"type": "function_call_output", "call_id": c.call_id, "output": output})
        if box.finished:
            break
    stats.seconds = round(time.time() - t0, 1)
    return stats
