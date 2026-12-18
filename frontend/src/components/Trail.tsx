import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

/** A step of the path from the welcome page to the page: pressable unless it is the last one. */
export interface TrailStep {
  label: string
  onClick?: () => void
  /** The paths of an icon, drawn before the label when the step is the last one. */
  icon?: ReactNode
}

interface Trail {
  steps: TrailStep[]
}

interface Value {
  trail: Trail | null
  setTrail: (trail: Trail | null) => void
  /** Goes back to the welcome page, the first step of every path. */
  onHome?: () => void
}

const TrailContext = createContext<Value>({ trail: null, setTrail: () => {} })

/** Holds the path of the page that is shown, which the header of the application says. */
export function TrailProvider({ children, onHome }: { children: ReactNode; onHome?: () => void }) {
  const [trail, setTrail] = useState<Trail | null>(null)
  const value = useMemo(() => ({ trail, setTrail, onHome }), [trail, onHome])
  return <TrailContext.Provider value={value}>{children}</TrailContext.Provider>
}

/** The path of the page that is shown, for the header. */
export function useCurrentTrail(): Trail | null {
  return useContext(TrailContext).trail
}

/** A page says where it is: from the welcome page to itself; `null` when it is not the one that is shown. The path is cleared when the page goes away. */
export function useTrail(steps: TrailStep[] | null) {
  const { setTrail } = useContext(TrailContext)
  const key = steps ? steps.map(s => s.label).join('›') : ''
  // The functions change at every render; the labels say when the path is another one.
  const latest = useMemo(() => (steps ? { steps } : null), [key]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!latest) return
    setTrail(latest)
    return () => setTrail(null)
  }, [latest, setTrail])
}

/** The path of a page: Welcome › its parents › the page. */
export function usePageTrail(page: { title: string; parents?: { label: string; onClick?: () => void }[]; icon?: ReactNode }) {
  const { t } = useTranslation()
  const { onHome } = useContext(TrailContext)
  useTrail([
    { label: t('navbar.welcome'), onClick: onHome },
    ...(page.parents ?? []),
    { label: page.title, icon: page.icon },
  ])
}

/** The icon of each page, drawn in the last step of its path (24×24, stroked). */
// eslint-disable-next-line react-refresh/only-export-components
export const TRAIL_ICONS = {
  setup: <path d="M12 2l2.4 6.6L21 11l-6.6 2.4L12 20l-2.4-6.6L3 11l6.6-2.4z" />,
  species: <><circle cx="11" cy="11" r="7" /><path d="m21 21-4.3-4.3" /></>,
  gallery: <><rect x="3" y="3" width="18" height="18" rx="2" /><circle cx="9" cy="9" r="2" /><path d="m21 15-3.1-3.1a2 2 0 0 0-2.8 0L6 21" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1" /></>,
  results: <><path d="M12 3 4 6v6c0 4.5 3.2 8 8 9 4.8-1 8-4.5 8-9V6z" /><path d="m9 12 2 2 4-4" /></>,
}
