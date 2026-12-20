import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import StepBar from './StepBar'

const LABELS = ['Source', 'Species', 'Period', 'Parameters']

describe('StepBar', () => {
  it('numbers the steps and names them in order', () => {
    render(<StepBar labels={LABELS} current={0} />)

    const items = screen.getAllByRole('listitem')
    expect(items.map((li) => li.textContent?.replace('›', ''))).toEqual(['01Source', '02Species', '03Period', '04Parameters'])
  })

  it('marks only the current step', () => {
    render(<StepBar labels={LABELS} current={2} />)

    const current = screen.getAllByRole('listitem').filter((li) => li.getAttribute('aria-current') === 'step')
    expect(current).toHaveLength(1)
    expect(current[0]).toHaveTextContent('Period')
  })
})
