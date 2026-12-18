import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import i18n from './i18n'

const api = vi.hoisted(() => ({ getState: vi.fn(), checkHealth: vi.fn(), checkVersion: vi.fn() }))
vi.mock('./api', () => ({ ACCESS_REFUSED: 'camtrap-access-refused', api, wasAccessRefused: () => false }))
vi.mock('./pages/SetupPage', () => ({ default: () => <p>the setup</p> }))
vi.mock('./pages/GalleryPage', () => ({ default: () => <p>gallery</p> }))
vi.mock('./pages/IndexPage', () => ({ default: () => <p>index</p> }))
vi.mock('./pages/ResultsPage', () => ({ default: () => <p>results</p> }))

import App from './App'

beforeEach(async () => {
  await i18n.changeLanguage('en')
  vi.clearAllMocks()
  api.getState.mockResolvedValue({ ready: false })
  api.checkHealth.mockResolvedValue(true)
  api.checkVersion.mockResolvedValue({ current: '1.0.0', update_available: false })
})

describe('App', () => {
  it('says the page was not opened by the app when the API refuses it (#156)', async () => {
    render(<App />)
    await screen.findByText('the setup')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    act(() => { window.dispatchEvent(new Event('camtrap-access-refused')) })
    expect(await screen.findByRole('alert')).toHaveTextContent('This page was not opened by the app')
  })

  it('says it in the language of the page', async () => {
    await i18n.changeLanguage('es')
    render(<App />)
    await screen.findByText('the setup')
    act(() => { window.dispatchEvent(new Event('camtrap-access-refused')) })
    expect(await screen.findByRole('alert')).toHaveTextContent('no la abrió la aplicación')
  })
})
