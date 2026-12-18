import { describe, expect, it } from 'vitest'
import type { WorkflowConfig } from '../types'
import { sessionStart, START_KEYS, startingValues } from './startingValues'

describe('the starting values of a session', () => {
  it('are the parameters of the settings, and nothing else of them', () => {
    const got = startingValues({
      show_welcome: false, output_dir: '/x', trapper_user: 'me', gap_seconds: 30, min_score: 0.7, review_order: 'time',
      include_burst_context: true,
    })
    expect(got).toEqual({ gap_seconds: 30, min_score: 0.7, review_order: 'time', include_burst_context: true })
  })

  it('leave the form as it is for the parameters that did not come', () => {
    expect(startingValues({})).toEqual({})
    expect(startingValues({ gap_seconds: 0 })).toEqual({ gap_seconds: 0 })      // 0 and false are values, not gaps
    expect(startingValues({ extended_confirmation: false })).toEqual({ extended_confirmation: false })
  })

  it('are the ten parameters of the setup', () => {
    expect(START_KEYS).toHaveLength(10)
  })
})

describe('where a new session starts from', () => {
  const left = { camtrap_dir: '/old', gap_seconds: 45, min_score: 0.3, session_name: 'last year', target_species: ['a'] } as unknown as WorkflowConfig

  it('is the session left, with a name of its own, and the settings do not touch it', () => {
    const got = sessionStart(left, { gap_seconds: 90, min_score: 0.9 })
    expect(got).toMatchObject({ camtrap_dir: '/old', gap_seconds: 45, min_score: 0.3, session_name: '' })
  })

  it('is the parameters of the settings when there is no session left', () => {
    expect(sessionStart(null, { gap_seconds: 90, min_score: 0.9, trapper_user: 'me' })).toEqual({ gap_seconds: 90, min_score: 0.9 })
    expect(sessionStart(undefined, { review_order: 'time' })).toEqual({ review_order: 'time' })
  })

  it('is nothing when there is neither', () => {
    expect(sessionStart(null, null)).toEqual({})
  })
})
