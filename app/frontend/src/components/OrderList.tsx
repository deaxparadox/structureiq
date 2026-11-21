'use client'
import { useState } from 'react'
import { getToken } from '@/lib/auth'
import AssumptionsPanel, { type Assumptions } from './AssumptionsPanel'

const API = process.env.NEXT_PUBLIC_API_URL

export interface OrderLine {
  section: string
  qty: number | null
  size: string
  length: string
  description: string
  footage: number
  unit: 'BF' | 'SF' | 'EA' | 'LF'
  category: string
  estimated: boolean
  basis: string
  sources: string[]
}

interface Props {
  projectId: string
  projectName: string
  rawJson: Record<string, unknown>
}

async function downloadPdf(projectId: string, projectName: string) {
  const res = await fetch(`${API}/api/projects/${projectId}/report`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  })
  if (!res.ok) {
    alert('Could not generate the order PDF')
    return
  }
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${projectName.replace(/[^\w\-.]/g, '_')}_order.pdf`
  a.click()
  URL.revokeObjectURL(url)
}

export default function OrderList({ projectId, projectName, rawJson }: Props) {
  // the order is recalculated in place when the estimator corrects an assumption
  const [data, setData] = useState<Record<string, unknown>>(rawJson)
  const order = (data.order as OrderLine[]) ?? []
  const settings = (data.settings as { notes?: string[] }) ?? {}
  const adjusted = (data.override_notes as string[]) ?? []
  const assumptions = data.assumptions as Assumptions | undefined
  const notes = [...((data.warnings as string[]) ?? []), ...(settings.notes ?? [])]
  const sections: Record<string, OrderLine[]> = {}
  for (const ln of order) (sections[ln.section] ??= []).push(ln)
  let n = 0
  let bf = 0
  let sf = 0
  for (const ln of order) {
    if (ln.unit === 'BF') bf += ln.footage || 0
    if (ln.unit === 'SF') sf += ln.footage || 0
  }

  return (
    <div className="space-y-6">
      <div className="bg-brand-gray rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-white text-xl font-bold">{projectName}</h2>
          <p className="text-gray-400 text-sm">
            {order.length} order lines · Board ftg {Math.round(bf).toLocaleString()} · Square ftg{' '}
            {Math.round(sf).toLocaleString()}
          </p>
        </div>
        <button
          onClick={() => downloadPdf(projectId, projectName)}
          className="bg-brand-yellow text-brand-black font-semibold px-5 py-2.5 rounded-lg hover:bg-yellow-400 transition text-sm"
        >
          Download Order PDF
        </button>
      </div>

      {assumptions && (
        <AssumptionsPanel
          key={JSON.stringify(assumptions)}
          projectId={projectId}
          assumptions={assumptions}
          onUpdated={setData}
        />
      )}

      {adjusted.length > 0 && (
        <div className="bg-brand-gray rounded-lg p-4 border-l-2 border-brand-yellow">
          <h3 className="text-brand-yellow font-semibold text-sm uppercase tracking-wider mb-2">Adjusted by you</h3>
          <ul className="list-disc pl-5 space-y-1 text-gray-300 text-xs">
            {adjusted.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </div>
      )}

      <p className="text-gray-400 text-xs">
        <span className="text-brand-yellow">*</span> estimated quantity (measured or derived from the drawings, not
        printed on the plans) — verify before ordering. Hover a line to see how it was derived.
      </p>

      {Object.entries(sections).map(([section, lines]) => (
        <div key={section} className="bg-brand-gray rounded-lg p-4 overflow-x-auto">
          <h3 className="text-brand-yellow font-semibold text-sm uppercase tracking-wider mb-3">{section}</h3>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-gray-400 text-xs text-left border-b border-brand-lightgray">
                <th className="py-1 pr-2">LN#</th>
                <th className="py-1 pr-2 text-right">QTY</th>
                <th className="py-1 pr-2">SIZE</th>
                <th className="py-1 pr-2">LENGTH</th>
                <th className="py-1 pr-2">DESCRIPTION</th>
                <th className="py-1 text-right">FOOTAGE</th>
              </tr>
            </thead>
            <tbody>
              {lines.map((ln) => {
                n += 1
                return (
                  <tr
                    key={n}
                    title={`${ln.basis}${ln.sources?.length ? ' — from ' + ln.sources.join(', ') : ''}`}
                    className="border-b border-brand-black/40 text-gray-200 hover:bg-brand-black/40"
                  >
                    <td className="py-1 pr-2 text-gray-500">{n}</td>
                    <td className="py-1 pr-2 text-right font-mono">
                      {ln.qty ?? ''}
                      {ln.estimated && <span className="text-brand-yellow">*</span>}
                    </td>
                    <td className="py-1 pr-2 font-mono">{ln.size}</td>
                    <td className="py-1 pr-2 font-mono">{ln.length}</td>
                    <td className="py-1 pr-2">{ln.description}</td>
                    <td className="py-1 text-right font-mono">{ln.footage ? Math.round(ln.footage).toLocaleString() : ''}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      ))}

      {notes.length > 0 && (
        <div className="bg-brand-gray rounded-lg p-4">
          <h3 className="text-brand-yellow font-semibold text-sm uppercase tracking-wider mb-2">
            AI notes / items to verify
          </h3>
          <ul className="list-disc pl-5 space-y-1 text-gray-300 text-xs">
            {notes.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
