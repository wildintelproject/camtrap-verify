import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, kindOfProblem } from './api'

/** #163: every error of the API is a problem detail (RFC 9457): what the page shows is its detail, and it tells the kinds apart by its type. */

function answer(status: number, body: unknown) {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: false, status, statusText: 'x', text: async () => (typeof body === 'string' ? body : JSON.stringify(body)) })))
}

describe('the kind of a problem', () => {
  it('is the last part of its type, and nothing for about:blank or for no problem', () => {
    expect(kindOfProblem({ type: 'https://wildintelproject.github.io/camtrap-verify/latest/errors/#no-session' })).toBe('no-session')
    expect(kindOfProblem({ type: 'about:blank' })).toBeUndefined()
    expect(kindOfProblem(undefined)).toBeUndefined()
  })
})

describe('an error of the API', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('says the detail of its problem and keeps the problem', async () => {
    const problem = { type: 'https://x/errors/#no-session', title: 'No session is open', status: 400, detail: 'No hay sesión activa.', instance: '/api/decisions' }
    answer(400, problem)
    const error = await api.getState().catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.message).toBe('No hay sesión activa.')
    expect(error.status).toBe(400)
    expect(error.kind).toBe('no-session')
    expect(error.problem).toEqual(problem)
  })

  it('says its title when it has no detail', async () => {
    answer(404, { type: 'about:blank', title: 'Not Found', status: 404 })
    expect((await api.getState().catch((e) => e)).message).toBe('Not Found')
  })

  it('keeps the fields that are wrong of a request that is not valid', async () => {
    const errors = [{ type: 'missing', loc: ['body', 'username'], msg: 'Field required' }]
    answer(422, { type: 'https://x/errors/#invalid-request', title: 'The request is not valid', status: 422, detail: 'username: Field required', errors })
    const error = await api.getState().catch((e) => e)
    expect(error.kind).toBe('invalid-request')
    expect(error.message).toBe('username: Field required')                                   // a sentence, not a list to print
    expect(error.problem.errors).toEqual(errors)
  })

  it('is the text of the answer when it is not a problem, whatever it is', async () => {
    answer(502, 'Bad Gateway')
    expect((await api.getState().catch((e) => e)).message).toBe('Bad Gateway')
    answer(500, '"just a string"')
    const error = await api.getState().catch((e) => e)
    expect(error.message).toBe('"just a string"')
    expect(error.kind).toBeUndefined()
    answer(500, { detail: { not: 'a sentence' } })                                              // not a problem: never "[object Object]"
    expect((await api.getState().catch((e) => e)).message).toContain('not')
  })
})
