import { describe, expect, it } from 'vitest'
import { START_KEYS, startingValues } from './startingValues'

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
