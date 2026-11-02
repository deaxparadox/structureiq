'use client'
import { useCallback, useState } from 'react'

interface Props {
  onFiles: (files: File[]) => void
}

const PLAN_FILE = /\.(pdf|dwg)$/i

// Keep only PDF/DWG files and cap at two candidates; the page decides what to do with them.
function pickPlanFiles(list: FileList | File[]): File[] {
  return Array.from(list).filter(f => PLAN_FILE.test(f.name)).slice(0, 2)
}

export default function UploadZone({ onFiles }: Props) {
  const [dragging, setDragging] = useState(false)

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragging(false)
    const files = pickPlanFiles(e.dataTransfer.files)
    if (files.length) onFiles(files)
  }, [onFiles])

  return (
    <div
      onDragOver={e => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition ${
        dragging ? 'border-brand-yellow bg-brand-yellow/10' : 'border-brand-lightgray hover:border-brand-yellow'
      }`}
      onClick={() => document.getElementById('pdf-input')?.click()}
    >
      <input
        id="pdf-input"
        type="file"
        accept=".pdf,.dwg"
        multiple
        className="hidden"
        onChange={e => {
          const files = pickPlanFiles(e.target.files ?? [])
          if (files.length) onFiles(files)
        }}
      />
      <p className="text-4xl mb-3">📄</p>
      <p className="text-white font-medium">Drop PDF or DWG here or click to browse</p>
      <p className="text-gray-500 text-sm mt-1">Structural or architectural plan set (.pdf, .dwg). Optionally select both a PDF and a DWG.</p>
    </div>
  )
}
