'use client'
import { useMemo, useState } from 'react'
import { recomputeOrder, type TakeoffOverrides } from '@/lib/api'

interface LevelValues {
  plate_height_ft: number | null
  exterior_stud: string | null
  interior_stud: string | null
}

interface LevelAssumption extends LevelValues {
  level: string
  ai: LevelValues
}

export interface Assumptions {
  levels: LevelAssumption[]
  roof_pitch: string | null
  ai_roof_pitch: string | null
  typical_hardware: boolean
}

interface Props {
  projectId: string
  assumptions: Assumptions
  onUpdated: (rawJson: Record<string, unknown>) => void
}

const HEIGHTS = [8, 9, 10, 11, 12, 14]
const STUDS = ['2x4', '2x6', '2x8']
const PITCHES = ['2:12', '3:12', '4:12', '5:12', '6:12', '7:12', '8:12', '9:12', '10:12', '12:12']

function withCurrent<T>(options: T[], current: T | null): T[] {
  return current !== null && !options.includes(current) ? [...options, current] : options
}

export default function AssumptionsPanel({ projectId, assumptions, onUpdated }: Props) {
  const initial = useMemo(() => {
    const h: Record<string, number> = {}
    const ext: Record<string, string> = {}
    const int: Record<string, string> = {}
    for (const lv of assumptions.levels) {
      if (lv.plate_height_ft) h[lv.level] = lv.plate_height_ft
      if (lv.exterior_stud) ext[lv.level] = lv.exterior_stud
      if (lv.interior_stud) int[lv.level] = lv.interior_stud
    }
    return { h, ext, int }
  }, [assumptions])

  const [heights, setHeights] = useState(initial.h)
  const [ext, setExt] = useState(initial.ext)
  const [int, setInt] = useState(initial.int)
  const [pitch, setPitch] = useState(assumptions.roof_pitch ?? assumptions.ai_roof_pitch ?? '')
  const [typicalHw, setTypicalHw] = useState(assumptions.typical_hardware)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const dirty =
    JSON.stringify([heights, ext, int, pitch, typicalHw]) !==
    JSON.stringify([initial.h, initial.ext, initial.int, assumptions.roof_pitch ?? assumptions.ai_roof_pitch ?? '', assumptions.typical_hardware])

  // Only send values that differ from what the AI assumed, so 'Reset' really means "back to the AI's reading".
  function buildOverrides(): TakeoffOverrides {
    const o: TakeoffOverrides = { plate_height_ft: {}, exterior_stud: {}, interior_stud: {}, roof_pitch: null, typical_hardware: typicalHw }
    for (const lv of assumptions.levels) {
      const name = lv.level
      if (heights[name] && heights[name] !== lv.ai.plate_height_ft) o.plate_height_ft[name] = heights[name]
      if (ext[name] && ext[name] !== lv.ai.exterior_stud) o.exterior_stud[name] = ext[name]
      if (int[name] && int[name] !== lv.ai.interior_stud) o.interior_stud[name] = int[name]
    }
    if (pitch && pitch !== assumptions.ai_roof_pitch) o.roof_pitch = pitch
    return o
  }

  async function submit(overrides: TakeoffOverrides) {
    setBusy(true)
    setError(null)
    try {
      const p = await recomputeOrder(projectId, overrides)
      if (p.raw_json) onUpdated(p.raw_json as Record<string, unknown>)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not recalculate the order')
    } finally {
      setBusy(false)
    }
  }

  function resetToAi() {
    const h: Record<string, number> = {}
    const e: Record<string, string> = {}
    const i: Record<string, string> = {}
    for (const lv of assumptions.levels) {
      if (lv.ai.plate_height_ft) h[lv.level] = lv.ai.plate_height_ft
      if (lv.ai.exterior_stud) e[lv.level] = lv.ai.exterior_stud
      if (lv.ai.interior_stud) i[lv.level] = lv.ai.interior_stud
    }
    setHeights(h)
    setExt(e)
    setInt(i)
    setPitch(assumptions.ai_roof_pitch ?? '')
    setTypicalHw(true)
    submit({ plate_height_ft: {}, exterior_stud: {}, interior_stud: {}, roof_pitch: null, typical_hardware: true })
  }

  const select = 'bg-brand-black border border-brand-lightgray rounded px-2 py-1 text-sm text-white focus:outline-none focus:border-brand-yellow'
  const aiHint = (changed: boolean, value: string | number | null, unit = '') =>
    changed && value !== null ? <span className="block text-[11px] text-gray-500 mt-0.5">AI: {value}{unit}</span> : null

  return (
    <div className="bg-brand-gray rounded-lg p-5 space-y-4">
      <div>
        <h3 className="text-brand-yellow font-semibold text-sm uppercase tracking-wider">Adjust assumptions</h3>
        <p className="text-gray-400 text-xs mt-1">
          Structural sheets often don&apos;t show wall heights, partition stud sizes or the roof pitch, so the AI had to assume
          them. Correct anything you know from the architectural plans and recalculate. The order updates in seconds without
          re-running the AI.
        </p>
      </div>

      {assumptions.levels.length > 0 && (
        <div className="overflow-x-auto">
          <table className="text-sm">
            <thead>
              <tr className="text-gray-400 text-xs text-left">
                <th className="py-1 pr-6 font-medium">Level</th>
                <th className="py-1 pr-6 font-medium">Wall height</th>
                <th className="py-1 pr-6 font-medium">Exterior studs</th>
                <th className="py-1 pr-6 font-medium">Interior studs</th>
              </tr>
            </thead>
            <tbody>
              {assumptions.levels.map((lv) => (
                <tr key={lv.level} className="align-top">
                  <td className="py-1.5 pr-6 text-gray-200 whitespace-nowrap">{lv.level}</td>
                  <td className="py-1.5 pr-6">
                    <select
                      aria-label={`${lv.level} wall height`}
                      className={select}
                      value={heights[lv.level] ?? ''}
                      onChange={(e) => setHeights({ ...heights, [lv.level]: Number(e.target.value) })}
                    >
                      {lv.plate_height_ft === null && heights[lv.level] === undefined && <option value="">—</option>}
                      {withCurrent(HEIGHTS, heights[lv.level] ?? null).map((h) => (
                        <option key={h} value={h}>{h} ft</option>
                      ))}
                    </select>
                    {aiHint(heights[lv.level] !== lv.ai.plate_height_ft, lv.ai.plate_height_ft, ' ft')}
                  </td>
                  <td className="py-1.5 pr-6">
                    <select
                      aria-label={`${lv.level} exterior studs`}
                      className={select}
                      value={ext[lv.level] ?? ''}
                      onChange={(e) => setExt({ ...ext, [lv.level]: e.target.value })}
                    >
                      {!ext[lv.level] && <option value="">—</option>}
                      {STUDS.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                    {aiHint(ext[lv.level] !== lv.ai.exterior_stud, lv.ai.exterior_stud)}
                  </td>
                  <td className="py-1.5 pr-6">
                    <select
                      aria-label={`${lv.level} interior studs`}
                      className={select}
                      value={int[lv.level] ?? ''}
                      onChange={(e) => setInt({ ...int, [lv.level]: e.target.value })}
                    >
                      {!int[lv.level] && <option value="">—</option>}
                      {STUDS.map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                    {aiHint(int[lv.level] !== lv.ai.interior_stud, lv.ai.interior_stud)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div className="flex flex-wrap items-end gap-6">
        <label className="text-sm text-gray-200">
          <span className="block text-gray-400 text-xs mb-1">Roof pitch (all roofs)</span>
          <select aria-label="Roof pitch" className={select} value={pitch} onChange={(e) => setPitch(e.target.value)}>
            {!pitch && <option value="">—</option>}
            {withCurrent(PITCHES, pitch || null).map((p) => (
              <option key={p} value={p}>{p}</option>
            ))}
          </select>
          {aiHint(pitch !== (assumptions.ai_roof_pitch ?? ''), assumptions.ai_roof_pitch)}
        </label>
        <label className="flex items-center gap-2 text-sm text-gray-200 pb-1">
          <input type="checkbox" checked={typicalHw} onChange={(e) => setTypicalHw(e.target.checked)} className="accent-yellow-400" />
          Include typical hardware (A35, H3, anchor bolts…)
        </label>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <button
          onClick={() => submit(buildOverrides())}
          disabled={!dirty || busy}
          className="bg-brand-yellow text-brand-black font-semibold px-4 py-2 rounded-lg hover:bg-yellow-400 transition text-sm disabled:opacity-40 disabled:cursor-not-allowed"
        >
          {busy ? 'Recalculating…' : 'Recalculate order'}
        </button>
        <button onClick={resetToAi} disabled={busy} className="text-gray-400 hover:text-white text-sm transition disabled:opacity-40">
          Reset to AI values
        </button>
        {error && <span className="text-red-400 text-xs">{error}</span>}
      </div>
    </div>
  )
}
