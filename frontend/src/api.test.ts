import { afterEach, describe, expect, it, vi } from 'vitest'
import { ACCESS_REFUSED, api, ApiError, reportAccessRefused } from './api'

function mockFetchOnce(response: Partial<Response> & { json?: () => unknown }) {
  const fetchMock = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: async () => ({}),
    ...response,
  } as Response)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('api', () => {
  it('encodes special characters in path query params', async () => {
    const fetchMock = mockFetchOnce({ json: async () => ({ species: [], study_start: null, study_end: null }) })

    await api.inspectDir('C:/Users/María Perez/datos & fotos')

    const [url] = fetchMock.mock.calls[0]
    expect(url).toBe(
      '/api/fs/inspect?path=C%3A%2FUsers%2FMar%C3%ADa%20Perez%2Fdatos%20%26%20fotos',
    )
  })

  it('reads as text the ids and dates the backend sends as numbers (#181)', async () => {
    const frame = { obsId: 7, mediaId: 'm1', img: 'i.jpg', ts: 20240101, prob: 0.9, burstRepObsId: 8 }
    const event = { key: 'k', siteId: '3', occasion: 1, rank: 1, totalSeqs: 1, repObsId: 7, maxProb: 0.9, frames: [frame, { ...frame, obsId: 9, burstRepObsId: undefined }] }
    mockFetchOnce({ json: async () => [event] })
    const [read] = await api.getEvents('sp', 1)
    expect(read.repObsId).toBe('7')
    expect(read.frames[0]).toMatchObject({ obsId: '7', ts: '20240101', burstRepObsId: '8' })
    expect('burstRepObsId' in read.frames[1]).toBe(false)

    mockFetchOnce({ json: async () => ({ confirmed: [7, 'a'], unsure: [9], corrections: {} }) })
    expect(await api.getDecisions('sp', 1)).toEqual({ confirmed: ['7', 'a'], unsure: ['9'], corrections: {} })

    mockFetchOnce({ json: async () => ({ species: [{ scientificName: 'S', species_safe: 'S', status: 'cross', has_candidates: true, mediaID: 5, observationID: 6, source: 'T' }, { scientificName: 'U', species_safe: 'U', status: 'none', has_candidates: false }] }) })
    const { species } = await api.getCross('3', 1)
    expect(species[0]).toMatchObject({ mediaID: '5', observationID: '6', source: 'T' })
    expect('mediaID' in species[1]).toBe(false)

    mockFetchOnce({ json: async () => ({ progress: { mode: 'rounds', iteration: 1, saved_at: 20240101, decisions: {}, chosen_rep: {}, corrections: {}, decision_times: {} } }) })
    expect((await api.getProgress('sp', 'rounds', 1)).progress?.saved_at).toBe('20240101')
    mockFetchOnce({ json: async () => ({ progress: null }) })
    expect((await api.getProgress('sp', 'rounds', 1)).progress).toBeNull()

    mockFetchOnce({ json: async () => [{ session_dir: '/s', last_opened: 'x', session_name: 7, target_species: [], study_start: 20240101, study_end: null }] })
    expect((await api.getRecentSessions())[0]).toMatchObject({ session_name: '7', study_start: '20240101', study_end: null })
  })

  it('sends POST requests with a JSON body and content-type header', async () => {
    const fetchMock = mockFetchOnce({ json: async () => ({ ok: true, removed: ['m1'] }) })

    await api.rejectBurst('media-123')

    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/reject')
    expect(options).toMatchObject({
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
    })
    expect(JSON.parse(options.body as string)).toEqual({ mediaId: 'media-123' })
  })

  it('sends PUT requests with a JSON body', async () => {
    const fetchMock = mockFetchOnce({ json: async () => ({ success: true, confirmed: 2 }) })

    await api.updateDecisions('lynx', ['k1', 'k2'])

    const [url, options] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/species/lynx/decisions')
    expect(options.method).toBe('PUT')
    expect(JSON.parse(options.body as string)).toEqual({ confirmed_keys: ['k1', 'k2'] })
  })

  it('throws with the response body text when the request fails', async () => {
    mockFetchOnce({ ok: false, status: 400, text: async () => 'No hay sesión activa.' })

    await expect(api.getResults()).rejects.toThrow('No hay sesión activa.')
  })

  it('falls back to statusText when reading the error body fails', async () => {
    mockFetchOnce({
      ok: false,
      status: 500,
      statusText: 'Internal Server Error',
      text: async () => {
        throw new Error('body already consumed')
      },
    })

    await expect(api.getResults()).rejects.toThrow('Internal Server Error')
  })

  it('sends whether to verify the certificate of the Trapper server', async () => {
    const fetchMock = mockFetchOnce({ json: async () => ({ ok: true, base_url: 'https://t', research_projects_count: 1 }) })

    await api.trapperLogin('https://t', 'u', 'p')
    await api.trapperLogin('https://t', 'u', 'p', false)

    expect(JSON.parse(fetchMock.mock.calls[0][1].body).verify_ssl).toBe(true)
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).verify_ssl).toBe(false)
  })

  it('keeps the status of an error of the backend', async () => {
    mockFetchOnce({ ok: false, status: 502, text: async () => JSON.stringify({ detail: 'certificado' }) })

    const error = await api.trapperLogin('https://t', 'u', 'p').catch((e) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(502)
    expect(error.message).toBe('certificado')
  })

  it('keeps the problem of an error of the backend and its kind, when it has one', async () => {
    const problem = { type: 'https://x/errors/#trapper-certificate', title: 'The certificate can\'t be verified', status: 502, detail: 'certificado' }
    mockFetchOnce({ ok: false, status: 502, text: async () => JSON.stringify(problem) })
    const error = await api.trapperLogin('https://t', 'u', 'p').catch((e) => e)
    expect(error.kind).toBe('trapper-certificate')
    expect(error.problem).toEqual(problem)
    expect(error.message).toBe('certificado')                                           // what the page shows is the detail

    mockFetchOnce({ ok: false, status: 401, text: async () => JSON.stringify({ type: 'about:blank', title: 'Unauthorized', status: 401, detail: 'no' }) })
    expect((await api.trapperLogin('https://t', 'u', 'p').catch((e) => e)).kind).toBeUndefined()
  })
})

describe('a request the API refuses because the app did not open the page (#156)', () => {
  it('tells the app, once, only for that refusal', async () => {
    const told = vi.fn()
    window.addEventListener(ACCESS_REFUSED, told)
    mockFetchOnce({ ok: false, status: 401, text: async () => JSON.stringify({ detail: 'wrong credentials' }) })   // Trapper's 401
    await api.trapperLogin('https://t', 'u', 'p').catch(() => {})
    expect(told).not.toHaveBeenCalled()
    mockFetchOnce({ ok: false, status: 401, text: async () => JSON.stringify({ type: 'https://x/errors/#not-opened-by-the-app', title: 'The page was not opened by the app', status: 401, detail: 'not opened' }) })
    await api.trapperLogin('https://t', 'u', 'p').catch(() => {})
    window.removeEventListener(ACCESS_REFUSED, told)
    expect(told).toHaveBeenCalledTimes(1)
  })
})

describe('reportAccessRefused, for the fetches that do not go through req (#156)', () => {
  it('tells the app only when the body says the page was not opened by it', () => {
    const told = vi.fn()
    window.addEventListener(ACCESS_REFUSED, told)
    reportAccessRefused('not json')
    reportAccessRefused(JSON.stringify({ detail: 'wrong credentials' }))
    expect(told).not.toHaveBeenCalled()
    reportAccessRefused(JSON.stringify({ type: 'https://x/errors/#not-opened-by-the-app', title: 'x', detail: 'x' }))
    window.removeEventListener(ACCESS_REFUSED, told)
    expect(told).toHaveBeenCalledTimes(1)
  })
})
