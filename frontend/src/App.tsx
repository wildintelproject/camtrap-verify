import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import UpdateBanner from './components/UpdateBanner'
import ConnectionBanner from './components/ConnectionBanner'
import { TrailProvider } from './components/Trail'
import GalleryPage from './pages/GalleryPage'
import IndexPage from './pages/IndexPage'
import ResultsPage from './pages/ResultsPage'
import SettingsPage from './pages/SettingsPage'
import SetupPage from './pages/SetupPage'
import WelcomePage from './pages/WelcomePage'
import { ACCESS_REFUSED, api, wasAccessRefused } from './api'

interface UpdateInfo { latest: string; releaseUrl: string }

export default function App() {
  return (
    <BrowserRouter>
      <Shell />
    </BrowserRouter>
  )
}

function Shell() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { t } = useTranslation()
  const [ready, setReady] = useState<boolean | null>(null)
  const [update, setUpdate] = useState<UpdateInfo | null>(null)
  const [updateDismissed, setUpdateDismissed] = useState(false)
  const [currentVersion, setCurrentVersion] = useState<string | null>(null)
  const [backendDown, setBackendDown] = useState(false)
  // The API refused the page: it was not opened by the app, or by an app started before (#156).
  const [accessRefused, setAccessRefused] = useState(wasAccessRefused)
  // Whether the welcome page is turned off (the preference ``show_welcome``); null until it has been read.
  const [welcomeHidden, setWelcomeHidden] = useState<boolean | null>(null)

  useEffect(() => {
    api.getState()
      .then((s) => setReady(s.ready))
      .catch(() => setReady(false))
  }, [])

  useEffect(() => {
    api.getPreferences()
      .then((p) => setWelcomeHidden(p.show_welcome === false))
      .catch(() => setWelcomeHidden(false))
  }, [])

  useEffect(() => {
    let cancelled = false
    async function ping() {
      const ok = await api.checkHealth()
      if (!cancelled) setBackendDown(!ok)
    }
    ping()
    const interval = setInterval(ping, 10_000)
    return () => { cancelled = true; clearInterval(interval) }
  }, [])

  useEffect(() => {
    const refused = () => setAccessRefused(true)
    window.addEventListener(ACCESS_REFUSED, refused)
    return () => window.removeEventListener(ACCESS_REFUSED, refused)
  }, [])

  useEffect(() => {
    api.checkVersion()
      .then((v) => {
        setCurrentVersion(v.current)
        if (v.update_available && v.latest && v.release_url)
          setUpdate({ latest: v.latest, releaseUrl: v.release_url })
      })
      .catch(() => {})
  }, [])

  if (ready === null || welcomeHidden === null) return (
    <div className="flex justify-center items-center min-h-screen bg-zinc-950">
      <div className="w-8 h-8 border-2 border-zinc-700 border-t-zinc-300 rounded-full animate-spin" />
    </div>
  )

  // What comes after the welcome page: the session that was left, or a new one.
  const afterWelcome = ready ? '/species' : '/setup'
  const goHome = () => navigate('/welcome')

  return (
    <TrailProvider onHome={goHome}>
      <div className="min-h-screen flex flex-col bg-zinc-50 dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100">
        <Navbar version={currentVersion} onHome={goHome} onOpenSettings={() => navigate('/settings')} settingsOpen={pathname === '/settings'} />
        {backendDown && <ConnectionBanner />}
        {accessRefused && !backendDown && (
          <div role="alert" className="bg-amber-50 dark:bg-amber-900/30 border-b border-amber-200 dark:border-amber-700 text-amber-800 dark:text-amber-200 text-sm text-center py-2 px-4">
            {t('connection.not_opened_by_the_app')}
          </div>
        )}
        {update && !updateDismissed && (
          <UpdateBanner
            latest={update.latest}
            releaseUrl={update.releaseUrl}
            onDismiss={() => setUpdateDismissed(true)}
          />
        )}
        <main className="flex-1">
          <Routes>
            <Route path="/" element={<Navigate to={welcomeHidden ? afterWelcome : '/welcome'} replace />} />
            <Route path="/welcome" element={
              <WelcomePage ready={ready} onSetup={() => setReady(true)} hidden={welcomeHidden} onHiddenChange={setWelcomeHidden} />
            } />
            <Route path="/settings" element={<SettingsPage version={currentVersion} onWelcomeHiddenChange={setWelcomeHidden} />} />
            <Route path="/setup" element={<SetupPage onSetup={() => setReady(true)} />} />
            <Route path="/species"
              element={ready ? <IndexPage /> : <Navigate to="/welcome" replace />}
            />
            <Route path="/gallery/:species"
              element={ready ? <GalleryPage /> : <Navigate to="/welcome" replace />}
            />
            <Route path="/results"
              element={ready ? <ResultsPage /> : <Navigate to="/welcome" replace />}
            />
          </Routes>
        </main>
        <Footer />
      </div>
    </TrailProvider>
  )
}
