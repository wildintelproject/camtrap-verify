import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18n from './i18n'

const api = vi.hoisted(() => ({
  getState: vi.fn(), getPreferences: vi.fn(), checkHealth: vi.fn(), checkVersion: vi.fn(),
}))
vi.mock('./api', () => ({ ACCESS_REFUSED: 'camtrap-access-refused', api, wasAccessRefused: () => false }))
vi.mock('./pages/WelcomePage', () => ({ default: () => <p>the welcome page</p> }))
vi.mock('./pages/SetupPage', () => ({ default: () => <p>the setup</p> }))
vi.mock('./pages/GalleryPage', () => ({ default: () => <p>gallery</p> }))
vi.mock('./pages/IndexPage', () => ({ default: () => <p>index</p> }))
vi.mock('./pages/ResultsPage', () => ({ default: () => <p>results</p> }))
vi.mock('./pages/SettingsPage', () => ({ default: () => <p>the settings</p> }))

import App from './App'

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  window.history.pushState({}, '', '/')
  api.getState.mockResolvedValue({ ready: false })
  api.getPreferences.mockResolvedValue({ show_welcome: true })
  api.checkHealth.mockResolvedValue(true)
  api.checkVersion.mockResolvedValue({ current: '1.0.0', update_available: false })
})

describe('the shell', () => {
  it('opens on the welcome page, with the header and the footer of the WildINTEL apps', async () => {
    render(<App />)
    expect(await screen.findByText('the welcome page')).toBeInTheDocument()
    expect(screen.getByText('CamTrap Verify')).toBeInTheDocument()
    expect(await screen.findByText('v1.0.0')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Go to the welcome page' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Help/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Language' })).toBeInTheDocument()
    expect(screen.getByTitle('Switch to light theme')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Settings' })).toBeInTheDocument()
    for (const name of ['WildINTEL project on GitHub', 'WildINTEL on Bluesky', 'WildINTEL on Facebook', 'WildINTEL website']) {
      expect(screen.getByRole('link', { name })).toBeInTheDocument()
    }
    expect(screen.getByRole('link', { name: new RegExp(`© ${new Date().getFullYear()} WildINTEL project`) })).toHaveAttribute('href', 'https://wildintel.eu/')
  })

  it('opens on the setup when the welcome page is turned off and there is no session', async () => {
    api.getPreferences.mockResolvedValue({ show_welcome: false })
    render(<App />)
    expect(await screen.findByText('the setup')).toBeInTheDocument()
  })

  it('opens on the session that was left when the welcome page is turned off', async () => {
    api.getPreferences.mockResolvedValue({ show_welcome: false })
    api.getState.mockResolvedValue({ ready: true })
    render(<App />)
    expect(await screen.findByText('index')).toBeInTheDocument()
  })

  it('goes back to the welcome page from the logo even when it is turned off', async () => {
    api.getPreferences.mockResolvedValue({ show_welcome: false })
    render(<App />)
    await screen.findByText('the setup')
    await userEvent.click(screen.getByRole('button', { name: 'Go to the welcome page' }))
    expect(await screen.findByText('the welcome page')).toBeInTheDocument()
  })

  it('opens on the welcome page when the preferences cannot be read', async () => {
    api.getPreferences.mockRejectedValue(new Error('no'))
    render(<App />)
    expect(await screen.findByText('the welcome page')).toBeInTheDocument()
  })

  it('says the page was not opened by the app when the API refuses it (#156)', async () => {
    render(<App />)
    await screen.findByText('the welcome page')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    act(() => { window.dispatchEvent(new Event('camtrap-access-refused')) })
    expect(await screen.findByRole('alert')).toHaveTextContent('This page was not opened by the app')
  })

  it('says it in the language of the page', async () => {
    await i18n.changeLanguage('es')
    render(<App />)
    await screen.findByText('the welcome page')
    act(() => { window.dispatchEvent(new Event('camtrap-access-refused')) })
    expect(await screen.findByRole('alert')).toHaveTextContent('no la abrió la aplicación')
  })

  it('opens the settings from the header', async () => {
    render(<App />)
    await screen.findByText('the welcome page')
    await userEvent.click(screen.getByRole('button', { name: 'Settings' }))
    expect(await screen.findByText('the settings')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Settings' })).toHaveAttribute('aria-pressed', 'true')
  })
})
