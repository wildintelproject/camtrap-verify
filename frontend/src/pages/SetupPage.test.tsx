import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import i18n from '../i18n'

const api = vi.hoisted(() => ({
  getState: vi.fn(), getRecentSessions: vi.fn(), getSpecies: vi.fn(), renameSession: vi.fn(), loadSession: vi.fn(),
  mcDefaults: vi.fn(), getPreferences: vi.fn(), trapperLogin: vi.fn(), trapperResearchProjects: vi.fn(), trapperClassificationProjects: vi.fn(),
  trapperGenerate: vi.fn(), trapperGenerateStatus: vi.fn(), inspectDir: vi.fn(), checkImages: vi.fn(), setup: vi.fn(),
}))
const ApiError = vi.hoisted(() => class extends Error {
  status: number
  kind?: string
  constructor(message: string, status: number, kind?: string) { super(message); this.status = status; this.kind = kind }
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
  api.getPreferences.mockResolvedValue({ show_welcome: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: '', trapper_user: '', trapper_verify_ssl: true })
})

function renderSetup() {
  return render(<MemoryRouter><SetupPage onSetup={vi.fn()} /></MemoryRouter>)
}

describe('local data formats', () => {
  async function openFormats() {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Local filesystem/ }))
  }

  it('offers Classifiers and reference next to the CamtrapDP, DeepFaune and CSV formats', async () => {
    await openFormats()
    for (const name of [/CamtrapDP directory|CamtrapDP folder/, /DeepFaune/, /Custom CSV|CSV/, /Classifiers and reference/]) {
      expect(screen.getAllByRole('button', { name }).length).toBeGreaterThan(0)
    }
  })

  it('keeps the source and the format chosen on show', async () => {
    await openFormats()
    await userEvent.click(screen.getByRole('button', { name: /Classifiers and reference/ }))

    expect(screen.getByRole('button', { name: /Local filesystem/ })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: /Classifiers and reference/, pressed: true })).toBeInTheDocument()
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

  it('goes on from a package already made, until another project is chosen', async () => {
    api.trapperClassificationProjects.mockResolvedValue({ results: [{ pk: 7, name: 'CP', is_active: true }, { pk: 8, name: 'Other', is_active: true }] })
    api.trapperGenerate.mockResolvedValue({ task_id: 't' })
    api.trapperGenerateStatus.mockResolvedValue({ status: 'done', path: '/packages/seven' })
    api.inspectDir.mockResolvedValue({ species: ['Sus scrofa'], study_start: '2025-11-01', study_end: '2025-11-30', datapackage_errors: [], vernacular_names: {} })
    await openTrapper()
    await userEvent.click(screen.getByRole('button', { name: /Test connection/ }))
    await screen.findByRole('option', { name: /RP/ })
    const [research, classification] = screen.getAllByRole('combobox')
    await userEvent.selectOptions(research, '1')
    await screen.findByRole('option', { name: 'CP' })
    await userEvent.selectOptions(classification, '7')
    expect(screen.queryByRole('button', { name: /^Next/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Generate|Download/ }))

    await userEvent.click(await screen.findByRole('button', { name: 'Edit Data source and format' }, { timeout: 5000 }))
    expect(screen.getByRole('button', { name: /^Next/ })).toBeInTheDocument()

    await userEvent.selectOptions(screen.getAllByRole('combobox')[1], '8')
    expect(screen.queryByRole('button', { name: /^Next/ })).not.toBeInTheDocument()
  }, 15000)

  describe('a generation that is given up', () => {
    let finish: () => void

    async function startGenerating() {
      api.trapperClassificationProjects.mockResolvedValue({ results: [{ pk: 7, name: 'CP', is_active: true }] })
      api.trapperGenerate.mockResolvedValue({ task_id: 't' })
      api.trapperGenerateStatus.mockReturnValue(new Promise((resolve) => {
        finish = () => resolve({ status: 'done', path: '/packages/seven' })
      }))
      await openTrapper()
      await userEvent.click(screen.getByRole('button', { name: /Test connection/ }))
      await screen.findByRole('option', { name: /RP/ })
      await userEvent.selectOptions(screen.getAllByRole('combobox')[0], '1')
      await screen.findByRole('option', { name: 'CP' })
      await userEvent.selectOptions(screen.getAllByRole('combobox')[1], '7')
      await userEvent.click(screen.getByRole('button', { name: /Generate CamtrapDP/ }))
      await waitFor(() => expect(api.trapperGenerateStatus).toHaveBeenCalled(), { timeout: 5000 })
    }

    async function expectNothingTaken() {
      finish()
      await new Promise((r) => setTimeout(r, 50))
      expect(api.inspectDir).not.toHaveBeenCalled()
      expect(screen.getByRole('region', { name: 'Data source and format' })).toHaveTextContent('How would you like to load the data?')
    }

    it('by the Cancel button', async () => {
      await startGenerating()
      await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))

      expect(screen.getByRole('button', { name: /Generate CamtrapDP/ })).toBeEnabled()
      await expectNothingTaken()
    }, 15000)

    it('by choosing another source', async () => {
      await startGenerating()
      await userEvent.click(screen.getByRole('button', { name: /Local filesystem/ }))

      await expectNothingTaken()
    }, 15000)
  })

  it('fills what was not touched when the settings arrive late, and keeps what was', async () => {
    let arrive: (v: unknown) => void = () => {}
    api.getPreferences.mockImplementation(() => new Promise((resolve) => { arrive = resolve }))
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Trapper instance/ }))
    await userEvent.type(await screen.findByPlaceholderText('https://trapper.example.com'), 'https://mine.example')
    await userEvent.click(screen.getByRole('switch', { name: /self-signed certificate/ }))                  // the user turned it on
    arrive({ show_welcome: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: 'https://saved.example', trapper_user: 'saved-user', trapper_verify_ssl: true })
    await waitFor(() => expect(screen.getByPlaceholderText('username')).toHaveValue('saved-user'))       // not touched: filled
    expect(screen.getByPlaceholderText('https://trapper.example.com')).toHaveValue('https://mine.example')  // typed: kept
    expect(screen.getByRole('switch', { name: /self-signed certificate/ })).toHaveAttribute('aria-checked', 'true')   // turned on: kept
  })

  it('applies the saved certificate option when the user has not touched the switch', async () => {
    let arrive: (v: unknown) => void = () => {}
    api.getPreferences.mockImplementation(() => new Promise((resolve) => { arrive = resolve }))
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Trapper instance/ }))
    arrive({ show_welcome: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: '', trapper_user: '', trapper_verify_ssl: false })
    await waitFor(() => expect(screen.getByRole('switch', { name: /self-signed certificate/ })).toHaveAttribute('aria-checked', 'true'))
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
    api.trapperLogin.mockRejectedValue(new ApiError('raw openssl text', 502, 'trapper-certificate'))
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

  it('comes filled in with the Trapper server, the user and the certificate option of the settings, but not a password', async () => {
    api.getPreferences.mockResolvedValue({ show_welcome: true, data_dir: '', output_dir: '', log_level: 'INFO', trapper_url: 'https://saved.example', trapper_user: 'saved-user', trapper_verify_ssl: false })
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Trapper instance/ }))
    expect(await screen.findByPlaceholderText('https://trapper.example.com')).toHaveValue('https://saved.example')
    expect(screen.getByPlaceholderText('username')).toHaveValue('saved-user')
    expect(screen.getByRole('switch', { name: /self-signed certificate/ })).toHaveAttribute('aria-checked', 'true')
    expect((document.querySelector('input[type="password"]') as HTMLInputElement).value).toBe('')
  })
})

describe('the wizard as a single page', () => {
  it('shows the steps together: the first one open and the others locked', async () => {
    renderSetup()

    expect(await screen.findByRole('region', { name: 'Data source and format' })).toHaveTextContent('How would you like to load the data?')
    expect(screen.getAllByRole('img', { name: 'Locked' })).toHaveLength(4)
    expect(screen.queryByText('Do you want to continue?')).not.toBeInTheDocument()
  })
})

describe('a dataset typed by hand', () => {
  const dataset = (species: string, year: number) => ({
    species: [species], study_start: `${year}-01-01`, study_end: `${year}-01-31`, datapackage_errors: [], vernacular_names: {},
  })

  beforeEach(() => {
    api.checkImages.mockResolvedValue({ total: 0, missing: 0, permission_denied: 0, ambiguous: [] })
    api.inspectDir.mockImplementation((path: string) => {
      if (path === '/a') return Promise.resolve(dataset('Sus scrofa', 2024))
      if (path === '/b') return Promise.resolve(dataset('Vulpes vulpes', 2025))
      return Promise.reject(new Error('no observations.csv'))
    })
  })

  async function inspectThenType(path: string) {
    renderSetup()
    await userEvent.click(await screen.findByRole('button', { name: /Local filesystem/ }))
    await userEvent.click(screen.getByRole('button', { name: i18n.t('setup.local_format_camtrapdp') }))
    const input = () => screen.getByPlaceholderText(i18n.t('setup.placeholder_data_dir'))
    await userEvent.type(input(), '/a')
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))
    await screen.findByRole('checkbox', { name: /Sus scrofa/ })
    await userEvent.click(screen.getByRole('button', { name: 'Edit Data source and format' }))
    await userEvent.clear(input())
    await userEvent.type(input(), path)
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))
  }

  it('takes the species and the period of the new one', async () => {
    await inspectThenType('/b')

    expect(await screen.findByRole('checkbox', { name: /Vulpes vulpes/ })).toBeChecked()
    expect(screen.queryByRole('checkbox', { name: /Sus scrofa/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))
    expect(screen.getByDisplayValue('2025-01-01')).toBeInTheDocument()
    expect(screen.getByDisplayValue('2025-01-31')).toBeInTheDocument()
  })

  it('keeps nothing of the previous one when the new one cannot be read', async () => {
    await inspectThenType('/nowhere')

    expect(await screen.findByText(i18n.t('setup.no_species'))).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /Sus scrofa/ })).not.toBeInTheDocument()
  })

  it('sends nothing of the session left that is not of the form', async () => {
    api.getState.mockResolvedValue({ ready: true, default_output_dir: '/out', config: { gap_seconds: 45, session_dir: '/s/old', archive_stats: {} } })
    api.setup.mockResolvedValue({ ok: true })
    await inspectThenType('/a')
    await screen.findByRole('checkbox', { name: /Sus scrofa/ })
    for (let step = 0; step < 3; step++) await userEvent.click(screen.getByRole('button', { name: /^Next/ }))
    await userEvent.click(screen.getByRole('button', { name: i18n.t('setup.submit') }))

    await waitFor(() => expect(api.setup).toHaveBeenCalled())
    const sent = api.setup.mock.calls[0][0]
    expect(sent.gap_seconds).toBe(45)
    expect(sent).not.toHaveProperty('session_dir')
    expect(sent).not.toHaveProperty('archive_stats')
  })

  it('does not go on with a species cut-off that would be dropped', async () => {
    await inspectThenType('/a')
    await screen.findByRole('checkbox', { name: /Sus scrofa/ })
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))           // to the period
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))           // to the parameters
    const cutoff = () => screen.getByLabelText(`${i18n.t('setup.label_min_score')} — Sus scrofa`)
    await userEvent.type(cutoff(), '7')
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))

    expect(await screen.findByText(i18n.t('setup.err_species_cutoff', { species: 'Sus scrofa' }))).toBeInTheDocument()
    await userEvent.clear(cutoff())
    await userEvent.type(cutoff(), '0.7')
    await userEvent.click(screen.getByRole('button', { name: /^Next/ }))
    expect(screen.queryByText(i18n.t('setup.err_species_cutoff', { species: 'Sus scrofa' }))).not.toBeInTheDocument()
  })

  it('is not read again when the path has not changed', async () => {
    await inspectThenType('/a')

    await screen.findByRole('checkbox', { name: /Sus scrofa/ })
    expect(api.inspectDir).toHaveBeenCalledTimes(1)
  })
})
