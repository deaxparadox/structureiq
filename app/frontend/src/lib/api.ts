import { clearToken, getToken } from './auth'
import type { ProjectDetail, ProjectOut, TokenResponse } from '@/types'

const API = process.env.NEXT_PUBLIC_API_URL

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  }
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (!(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`${API}${path}`, { ...options, headers })
  if (!res.ok) {
    // An expired/invalid token (8h expiry) otherwise surfaces as a raw "Invalid
    // token" dead-end error on whatever page made the call. Clear it and send the
    // user back to log in instead of leaving them stuck with no way forward.
    if (res.status === 401 && path !== '/api/auth/login') {
      clearToken()
      if (typeof window !== 'undefined') window.location.href = '/login'
    }
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(err.detail ?? `Request failed: ${res.status}`)
  }
  return res.json() as Promise<T>
}

export async function login(username: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  })
}

export async function register(username: string, password: string, inviteCode: string): Promise<TokenResponse> {
  return request<TokenResponse>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify({ username, password, invite_code: inviteCode }),
  })
}

export async function listProjects(): Promise<ProjectOut[]> {
  return request<ProjectOut[]>('/api/projects')
}

export async function getProject(id: string): Promise<ProjectDetail> {
  return request<ProjectDetail>(`/api/projects/${id}`)
}

export async function uploadProject(name: string, file: File, file2?: File): Promise<ProjectOut> {
  const form = new FormData()
  form.append('name', name)
  form.append('file', file)
  if (file2) form.append('file2', file2)
  return request<ProjectOut>('/api/projects/upload', { method: 'POST', body: form })
}

export interface TakeoffOverrides {
  plate_height_ft: Record<string, number>
  exterior_stud: Record<string, string>
  interior_stud: Record<string, string>
  roof_pitch: string | null
  typical_hardware: boolean
}

/** Rebuild a takeoff order from the saved takeoff with the estimator's corrections (no AI re-run). */
export async function recomputeOrder(id: string, overrides: TakeoffOverrides): Promise<ProjectDetail> {
  return request<ProjectDetail>(`/api/projects/${id}/recompute`, {
    method: 'POST',
    body: JSON.stringify(overrides),
  })
}

export async function deleteProject(id: string): Promise<void> {
  await request<void>(`/api/projects/${id}`, { method: 'DELETE' })
}

export function getReportUrl(id: string): string {
  return `${API}/api/projects/${id}/report`
}
