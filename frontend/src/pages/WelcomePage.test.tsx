import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  getState: vi.fn(), getRecentSessions: vi.fn(), getSpecies: vi.fn(), renameSession: vi.fn(), loadSession: vi.fn(),
  setShowWelcome: vi.fn(),
}))
const ApiError = vi.hoisted(() => class extends Error {
  status: number
  code?: string
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code }
})
vi.mock('../api', () => ({ api, ApiError }))

import WelcomePage from './WelcomePage'

const recent = [
  { session_dir: '/s/a', last_opened: '2026-11-10T10:00:00', session_name: 'Doñana spring 2023', target_species: ['Cervus elaphus', 'Sus scrofa'], study_start: '2025-11-01', study_end: '2025-11-30' },
  { session_dir: '/s/b', last_opened: '2026-11-09T10:00:00', session_name: '', target_species: ['Vulpes vulpes'], study_start: null, study_end: null },
]

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.getState.mockResolvedValue({ ready: false, default_output_dir: '/out' })
  api.getRecentSessions.mockResolvedValue(recent)
  api.getSpecies.mockResolvedValue([])
})

function renderSetup() {
  return render(<MemoryRouter><WelcomePage ready={false} onSetup={vi.fn()} hidden={false} onHiddenChange={vi.fn()} /></MemoryRouter>)
}

describe('recent sessions on the welcome page', () => {
  it('shows the name with the species below it, and the species alone for an unnamed session', async () => {
    renderSetup()
    const named = await screen.findByRole('button', { name: 'Open Doñana spring 2023' })
    expect(within(named).getByText('Doñana spring 2023')).toBeInTheDocument()
    expect(within(named).getByText('Cervus elaphus, Sus scrofa')).toBeInTheDocument()
    const unnamed = screen.getByRole('button', { name: 'Open Vulpes vulpes' })
    expect(within(unnamed).getByText('Vulpes vulpes')).toBeInTheDocument()
  })

  it('opens a session by its folder when its row is pressed', async () => {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: 'Open Doñana spring 2023' }))
    await waitFor(() => expect(api.loadSession).toHaveBeenCalledWith('/s/a'))
  })

  it('renames a session from the list and refreshes the list', async () => {
    api.renameSession.mockResolvedValue({ session_dir: '/s/b', session_name: 'Foxes' })
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: 'Rename Vulpes vulpes' }))
    const box = screen.getByRole('textbox')
    expect(box).toHaveValue('')
    await userEvent.type(box, 'Foxes{Enter}')
    await waitFor(() => expect(api.renameSession).toHaveBeenCalledWith('/s/b', 'Foxes'))
    await waitFor(() => expect(api.getRecentSessions).toHaveBeenCalledTimes(2))     // the list is read again
    expect(screen.queryByRole('textbox')).toBeNull()
  })

  it('does not open the session while renaming it', async () => {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: 'Rename Doñana spring 2023' }))
    expect(screen.getByRole('textbox')).toHaveValue('Doñana spring 2023')
    expect(api.loadSession).not.toHaveBeenCalled()
  })
})

describe('the welcome page', () => {
  it('opens the new session setup', async () => {
    renderSetup()
    expect(await screen.findByRole('heading', { name: 'CamTrap Verify' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Start verifying/ })).toBeInTheDocument()
  })

  it('says its choice of not being shown again, and keeps it', async () => {
    api.setShowWelcome.mockResolvedValue({ show_welcome: false })
    const onHiddenChange = vi.fn()
    render(<MemoryRouter><WelcomePage ready={false} onSetup={vi.fn()} hidden={false} onHiddenChange={onHiddenChange} /></MemoryRouter>)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Do not show this page again' }))
    await waitFor(() => expect(api.setShowWelcome).toHaveBeenCalledWith(false))
    expect(onHiddenChange).toHaveBeenCalledWith(true)
  })

  it('shows the tick on when the page is hidden, and turns it back on', async () => {
    api.setShowWelcome.mockResolvedValue({ show_welcome: true })
    const onHiddenChange = vi.fn()
    render(<MemoryRouter><WelcomePage ready={false} onSetup={vi.fn()} hidden onHiddenChange={onHiddenChange} /></MemoryRouter>)
    const box = await screen.findByRole('checkbox', { name: 'Do not show this page again' })
    expect(box).toBeChecked()
    await userEvent.click(box)
    await waitFor(() => expect(api.setShowWelcome).toHaveBeenCalledWith(true))
    expect(onHiddenChange).toHaveBeenCalledWith(false)
  })

  it('does not change the tick when the setting could not be saved', async () => {
    api.setShowWelcome.mockRejectedValue(new Error('disk full'))
    const onHiddenChange = vi.fn()
    render(<MemoryRouter><WelcomePage ready={false} onSetup={vi.fn()} hidden={false} onHiddenChange={onHiddenChange} /></MemoryRouter>)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Do not show this page again' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('disk full')
    expect(onHiddenChange).not.toHaveBeenCalled()
  })
})
