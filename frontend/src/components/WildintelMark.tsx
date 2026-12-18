/** The mark of the WildINTEL project — a ring, without its name — drawn as in wildintel-publisher:
 * beside the icon of the app in the header, and with its name where the app says whose tool it is. */

/** The ring of the header: neon strokes that swirl, green on the left and blue on the right, with a glow, and the two hollow nodes of a circuit at the top and at the
 * bottom, where the thin outer ring is open. */
export function CircuitRingMark({ size = 48, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" strokeLinecap="round" aria-hidden="true" className={className}>
      <defs>
        <linearGradient id="wildintel-neon" gradientUnits="userSpaceOnUse" x1="6" y1="12" x2="58" y2="54">
          <stop offset="0" stopColor="#4dff5e" />
          <stop offset="0.45" stopColor="#2ff0a0" />
          <stop offset="1" stopColor="#20b8ff" />
        </linearGradient>
        <filter id="wildintel-glow" x="-25%" y="-25%" width="150%" height="150%">
          <feGaussianBlur stdDeviation="0.75" result="blur" />
          <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
        </filter>
      </defs>
      <g stroke="url(#wildintel-neon)" filter="url(#wildintel-glow)">
        {/* the thin outer ring, open at the top and at the bottom, ending in the nodes */}
        <path d="M35.6 5.2 A27.4 27.4 0 0 1 35.6 58.8" strokeWidth="1" />
        <path d="M28.4 58.8 A27.4 27.4 0 0 1 28.4 5.2" strokeWidth="1" />
        <circle cx="26.6" cy="4.5" r="1.7" strokeWidth="0.8" />
        <circle cx="37.4" cy="4.5" r="1.7" strokeWidth="0.8" />
        <circle cx="26.6" cy="59.5" r="1.7" strokeWidth="0.8" />
        <circle cx="37.4" cy="59.5" r="1.7" strokeWidth="0.8" />
        {/* the swirl: rings that do not quite close, thick where they cross */}
        <ellipse cx="32" cy="32" rx="22.4" ry="21.6" strokeWidth="2.3" transform="rotate(-32 32 32)" strokeDasharray="112 14" />
        <ellipse cx="31.4" cy="32.6" rx="19.6" ry="20.6" strokeWidth="1.6" transform="rotate(30 31.4 32.6)" strokeDasharray="96 16" />
        <ellipse cx="32.6" cy="31.4" rx="25.2" ry="24.2" strokeWidth="1" transform="rotate(-70 32.6 31.4)" strokeDasharray="120 18" />
        <ellipse cx="32" cy="32" rx="16.6" ry="17.4" strokeWidth="0.9" transform="rotate(64 32 32)" strokeDasharray="70 14" />
        <ellipse cx="32.2" cy="31.8" rx="21" ry="22.4" strokeWidth="0.8" transform="rotate(110 32.2 31.8)" strokeDasharray="60 20" />
        {/* a few short strokes that trail off */}
        <path d="M14.4 21.5 A19.4 19.4 0 0 1 22.6 12.6" strokeWidth="0.9" />
        <path d="M49.6 43.4 A19.4 19.4 0 0 1 41.2 51.6" strokeWidth="0.9" />
        <path d="M19.6 50.2 A21.6 21.6 0 0 0 30 53.6" strokeWidth="0.9" />
      </g>
    </svg>
  )
}

/** The ring as an icon like the one of the app — the same dark green square —, to put on the left of it: always the ring of the WildINTEL project, then the deer. */
export function WildintelIcon({ size = 48, className = '' }: { size?: number; className?: string }) {
  return (
    <span aria-hidden="true" style={{ width: size, height: size }} className={`flex shrink-0 items-center justify-center overflow-hidden rounded-xl bg-[#092822] ${className}`}>
      <CircuitRingMark size={Math.round(size * 0.9)} />
    </span>
  )
}

/** A ring made of a few strokes that do not quite meet, as brushed. In the colour of the text around it. */
export function RingMark({ size = 20, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeLinecap="round" aria-hidden="true" className={className}>
      <ellipse cx="32" cy="32" rx="27" ry="25.5" strokeWidth="2.4" transform="rotate(-24 32 32)" strokeDasharray="150 20" />
      <ellipse cx="31" cy="33" rx="24.5" ry="25.5" strokeWidth="3.2" transform="rotate(38 31 33)" strokeDasharray="140 16" />
      <ellipse cx="33" cy="31.5" rx="22" ry="21" strokeWidth="1.8" transform="rotate(-70 33 31.5)" strokeDasharray="120 14" />
      <ellipse cx="32" cy="32" rx="18" ry="19" strokeWidth="1.2" transform="rotate(12 32 32)" strokeDasharray="100 10" />
    </svg>
  )
}

/** The ring and the name of the project, as its logo: the brush ring and WildINTEL in a light face, in the colour of the text around it — grey on the dark theme. */
export function WildintelWordmark({ size = 22, className = '' }: { size?: number; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 font-light tracking-wide leading-none ${className}`} style={{ fontSize: size }}>
      <RingMark size={Math.round(size * 1.35)} />
      <span>WildINTEL</span>
    </span>
  )
}
