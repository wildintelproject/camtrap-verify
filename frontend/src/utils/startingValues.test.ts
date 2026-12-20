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

describe('where a new session starts from in normal mode', () => {
  const left = {
    camtrap_dir: '/old', occasion_days: 7, min_score: 0.3, gap_seconds: 45, classified_by: 'someone', review_order: 'time', output_dir: '/elsewhere',
    min_score_by_species: { a: 0.9 }, extended_confirmation: true,
  } as unknown as WorkflowConfig

  it('keeps of the session left what the wizard shows, and takes the rest from the settings', () => {
    const got = sessionStart(left, { expert: false, gap_seconds: 90, classified_by: 'expert_review', review_order: 'score', occasion_days: 5, min_score: 0.5 })

    expect(got).toMatchObject({ camtrap_dir: '/old', occasion_days: 7, min_score: 0.3 })
    expect(got).toMatchObject({ gap_seconds: 90, classified_by: 'expert_review', review_order: 'score', output_dir: '', min_score_by_species: {} })
    expect(got).not.toHaveProperty('extended_confirmation')          // the settings did not say: the form keeps its own
  })

  it('takes everything from the session left in expert mode', () => {
    expect(sessionStart(left, { expert: true, gap_seconds: 90 })).toMatchObject({ gap_seconds: 45, output_dir: '/elsewhere' })
  })

  it('does not take as the folder of the next session what an imported one said of itself', () => {
    for (const output_dir of ['/out/a_imported/camtrap_dp_verified', 'C:\\out\\a_imported\\camtrap_dp_verified']) {
      expect(sessionStart({ ...left, output_dir }, { expert: true }).output_dir).toBe('')
    }
  })
})
