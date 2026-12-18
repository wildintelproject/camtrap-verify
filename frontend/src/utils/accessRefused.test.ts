import { afterEach, describe, expect, it, vi } from 'vitest'
import { ACCESS_REFUSED } from '../api'
import { downloadFromServer } from './download'
import { isPermissionDenied } from './imageError'

const refusal = () => new Response(JSON.stringify({ detail: 'not opened', code: 'access_refused' }), { status: 401 })

describe('the fetches that do not go through api.ts tell the app when the page was not opened by it (#156)', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('a download', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => refusal()))
    const told = vi.fn()
    window.addEventListener(ACCESS_REFUSED, told)
    await expect(downloadFromServer('/api/x', 'x.zip')).rejects.toThrow()
    window.removeEventListener(ACCESS_REFUSED, told)
    expect(told).toHaveBeenCalledTimes(1)
  })

  it('the check of an image that failed, which is not a permission problem', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => refusal()))
    const told = vi.fn()
    window.addEventListener(ACCESS_REFUSED, told)
    expect(await isPermissionDenied('/api/image/1')).toBe(false)
    window.removeEventListener(ACCESS_REFUSED, told)
    expect(told).toHaveBeenCalledTimes(1)
  })
})
