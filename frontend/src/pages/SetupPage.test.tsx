import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  getState: vi.fn(), getRecentSessions: vi.fn(), getSpecies: vi.fn(), renameSession: vi.fn(), loadSession: vi.fn(),
  mcDefaults: vi.fn(), trapperLogin: vi.fn(), trapperResearchProjects: vi.fn(), trapperClassificationProjects: vi.fn(),
}))
const ApiError = vi.hoisted(() => class extends Error {
  status: number
  code?: string
  constructor(message: string, status: number, code?: string) { super(message); this.status = status; this.code = code }
})
vi.mock('../api', () => ({ api, ApiError }))

import SetupPage from './SetupPage'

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
  api.mcDefaults.mockResolvedValue({ output_dir: '/out/conversions' })
})

function renderSetup() {
  return render(<MemoryRouter><SetupPage ready={false} onSetup={vi.fn()} /></MemoryRouter>)
}

describe('recent sessions on the welcome screen', () => {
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

describe('local data formats', () => {
  async function openFormats() {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Start verifying/ }))
    await userEvent.click(await screen.findByRole('button', { name: /Local filesystem/ }))
  }

  it('offers Classifiers and reference next to the CamtrapDP, DeepFaune and CSV formats', async () => {
    await openFormats()
    for (const name of [/CamtrapDP directory|CamtrapDP folder/, /DeepFaune/, /Custom CSV|CSV/, /Classifiers and reference/]) {
      expect(screen.getAllByRole('button', { name }).length).toBeGreaterThan(0)
    }
  })

  it('opens the combination form from that option', async () => {
    await openFormats()
    await userEvent.click(screen.getByRole('button', { name: /Classifiers and reference/ }))
    expect(await screen.findByRole('heading', { name: 'Classifiers and reference' })).toBeInTheDocument()
  })
})

describe('Trapper connection', () => {
  async function openTrapper() {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Start verifying/ }))
    await userEvent.click(await screen.findByRole('button', { name: /Trapper instance/ }))
    await userEvent.type(await screen.findByPlaceholderText('https://trapper.example.com'), 'https://trapper.example')
    await userEvent.type(screen.getByPlaceholderText('username'), 'me')
    await userEvent.type(document.querySelector('input[type="password"]') as HTMLElement, 'pw')
  }
  const selfSigned = () => screen.getByRole('switch', { name: /self-signed certificate/ })

  beforeEach(() => {
    api.trapperLogin.mockResolvedValue({ ok: true, base_url: 'https://trapper.example', research_projects_count: 1 })
    api.trapperResearchProjects.mockResolvedValue({ results: [{ pk: 1, name: 'RP', acronym: 'R' }] })
  })

  it('verifies the certificate unless the switch is turned on', async () => {
    await openTrapper()
    expect(selfSigned()).toHaveAttribute('aria-checked', 'false')
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    await waitFor(() => expect(api.trapperLogin).toHaveBeenCalledWith('https://trapper.example', 'me', 'pw', true))
  })

  it('sends that the certificate is self-signed when the switch is on', async () => {
    await openTrapper()
    await userEvent.click(selfSigned())
    expect(selfSigned()).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    await waitFor(() => expect(api.trapperLogin).toHaveBeenCalledWith('https://trapper.example', 'me', 'pw', false))
  })

  it('forgets the connection and its projects when the switch changes', async () => {
    await openTrapper()
    await userEvent.click(selfSigned())
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    expect(await screen.findByText(/Connection OK/)).toBeInTheDocument()
    await userEvent.click(selfSigned())
    expect(screen.queryByText(/Connection OK/)).toBeNull()
    expect(screen.queryByRole('option', { name: /RP/ })).toBeNull()
  })

  it('explains a certificate that cannot be verified instead of showing the raw answer', async () => {
    api.trapperLogin.mockRejectedValue(new ApiError('raw openssl text', 502, 'ssl_certificate'))
    await openTrapper()
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    expect(await screen.findByText(/certificate of the server could not be verified/)).toBeInTheDocument()
    expect(screen.queryByText('raw openssl text')).toBeNull()
  })

  it('shows what the backend said for a 502 that is not about the certificate', async () => {
    api.trapperLogin.mockRejectedValue(new ApiError('Bad gateway', 502))
    await openTrapper()
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    expect(await screen.findByText('Bad gateway')).toBeInTheDocument()
  })

  it('cannot generate until the connection is tested, and again after the switch changes', async () => {
    api.trapperClassificationProjects.mockResolvedValue({ results: [{ pk: 9, name: 'CP', is_active: true }] })
    await openTrapper()
    const generate = screen.getByRole('button', { name: 'Generate CamtrapDP' })
    await userEvent.click(selfSigned())
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    await screen.findByText(/Connection OK/)
    await userEvent.selectOptions(screen.getAllByRole('combobox')[0], '1')
    await waitFor(() => expect(screen.getAllByRole('combobox')[1]).toBeEnabled())
    await userEvent.selectOptions(screen.getAllByRole('combobox')[1], '9')
    expect(generate).toBeEnabled()
    await userEvent.click(selfSigned())
    expect(generate).toBeDisabled()
  })

  it('ignores the answer of a test that the switch overtook', async () => {
    let finish!: (v: unknown) => void
    api.trapperLogin.mockReturnValue(new Promise(r => { finish = r }))
    await openTrapper()
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    await userEvent.click(selfSigned())
    finish({ ok: true, base_url: 'https://trapper.example', research_projects_count: 1 })
    await waitFor(() => expect(api.trapperResearchProjects).toHaveBeenCalled())
    expect(screen.queryByText(/Connection OK/)).toBeNull()
  })

  it('shows what the backend said for any other error', async () => {
    api.trapperLogin.mockRejectedValue(new ApiError('Credenciales incorrectas', 401))
    await openTrapper()
    await userEvent.click(screen.getByRole('button', { name: 'Test connection' }))
    expect(await screen.findByText('Credenciales incorrectas')).toBeInTheDocument()
  })
})
