import { reportAccessRefused } from '../api'

export async function isPermissionDenied(src: string): Promise<boolean> {
  try {
    const res = await fetch(src)
    if (res.status === 401) reportAccessRefused(await res.text())
    return res.status === 403
  } catch {
    return false
  }
}
