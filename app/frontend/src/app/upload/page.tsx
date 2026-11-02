'use client'
import { useState } from 'react'
import { useRouter } from 'next/navigation'
import Link from 'next/link'
import { uploadProject } from '@/lib/api'
import UploadZone from '@/components/UploadZone'

const extOf = (f: File) => f.name.split('.').pop()?.toLowerCase() ?? ''
const SAME_TYPE_ERROR = 'Select one PDF and one DWG, not two of the same type.'
const hasSameType = (fs: File[]) => new Set(fs.map(extOf)).size < fs.length

export default function UploadPage() {
  const router = useRouter()
  const [files, setFiles] = useState<File[]>([])
  const [name, setName] = useState('')
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState('')

  // A new selection replaces an earlier file of the same type. A selection holding two same-type files is rejected
  // here and never stored, so `files` always holds at most one PDF and one DWG.
  function handleFiles(fs: File[]) {
    if (hasSameType(fs)) {
      setError(SAME_TYPE_ERROR)
      return
    }
    setFiles(prev => [...prev.filter(p => !fs.some(f => extOf(f) === extOf(p))), ...fs])
    setError('')
    if (!name && fs[0]) setName(fs[0].name.replace(/\.(pdf|dwg)$/i, ''))
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (files.length === 0) return
    if (files.length > 2 || hasSameType(files)) {
      setError(SAME_TYPE_ERROR)
      return
    }
    setUploading(true)
    setError('')
    try {
      const project = await uploadProject(name, files[0], files[1])
      router.push(`/projects/${project.id}/progress`)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
      setUploading(false)
    }
  }

  return (
    <div className="min-h-screen bg-brand-black">
      <header className="bg-brand-gray border-b border-brand-lightgray px-6 py-4 flex items-center gap-4">
        <Link href="/dashboard" className="text-gray-400 hover:text-white text-sm">← Dashboard</Link>
        <h1 className="text-brand-yellow font-bold text-lg">New Estimate</h1>
      </header>

      <main className="max-w-xl mx-auto px-4 py-10">
        <form onSubmit={handleSubmit} className="space-y-6">
          <UploadZone onFiles={handleFiles} />

          {files.length > 0 && (
            <div className="bg-brand-gray rounded p-3 text-sm text-gray-300">
              Selected:{' '}
              {files.map((f, i) => (
                <span key={`${f.name}-${i}`}>
                  {i > 0 && ', '}
                  <span className="text-white font-medium">{f.name}</span>
                  {' '}({(f.size / 1024 / 1024).toFixed(1)} MB)
                </span>
              ))}
            </div>
          )}

          <div>
            <label className="block text-sm font-medium text-gray-300 mb-1">Project Name</label>
            <input
              type="text"
              value={name}
              onChange={e => setName(e.target.value)}
              required
              placeholder="e.g. San Vicente Residence"
              className="w-full bg-brand-black border border-brand-lightgray rounded px-3 py-2 text-white focus:outline-none focus:border-brand-yellow"
            />
          </div>

          {error && <p className="text-red-400 text-sm">{error}</p>}

          <button
            type="submit"
            disabled={files.length === 0 || uploading}
            className="w-full bg-brand-yellow text-brand-black font-bold py-3 rounded hover:opacity-90 disabled:opacity-40 transition"
          >
            {uploading ? 'Uploading...' : 'Start Analysis'}
          </button>
        </form>
      </main>
    </div>
  )
}
