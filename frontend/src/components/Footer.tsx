import { useTranslation } from 'react-i18next'

const iconLink = 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100 transition-colors'

/** Where the WildINTEL project is: its website, its code, and its pages on Bluesky and Facebook. */
export const WEBSITE_URL = 'https://wildintel.eu/'
export const GITHUB_URL = 'https://github.com/wildintelproject'
export const BLUESKY_URL = 'https://bsky.app/profile/wildintel.bsky.social'
export const FACEBOOK_URL = 'https://www.facebook.com/people/WildIntel/61556603674655/'

/** A link of the footer that opens in another tab, with its icon (a 24 × 24 drawing). */
function IconLink({ href, label, children }: { href: string; label: string; children: React.ReactNode }) {
  return (
    <a className={iconLink} href={href} target="_blank" rel="noopener noreferrer" title={label} aria-label={label}>
      <svg width="18" height="18" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">{children}</svg>
    </a>
  )
}

export default function Footer() {
  const { t } = useTranslation()
  return (
    <footer className="border-t border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 mt-8 print:hidden">
      <div className="max-w-screen-2xl mx-auto px-4 py-4 flex items-center justify-between text-sm text-zinc-500 dark:text-zinc-400">
        <a className="hover:text-zinc-900 dark:hover:text-zinc-100 hover:underline underline-offset-4 transition-colors" href={WEBSITE_URL} target="_blank" rel="noopener noreferrer"
           title={t('footer.website')}>
          {t('footer.copyright', { year: new Date().getFullYear() })}
        </a>

        <div className="flex items-center gap-4">
          <IconLink href={GITHUB_URL} label={t('footer.github')}>
            <path fill="currentColor" d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12" />
          </IconLink>
          <IconLink href={BLUESKY_URL} label={t('footer.bluesky')}>
            <path fill="currentColor" d="M12 10.8c-1.087-2.114-4.046-6.053-6.798-7.995C2.566.944 1.561 1.266.902 1.565.139 1.908 0 3.08 0 3.768c0 .69.378 5.65.624 6.479.815 2.736 3.713 3.66 6.383 3.364.136-.02.275-.039.415-.056-.138.022-.276.04-.415.056-3.912.58-7.387 2.005-2.83 7.078 5.013 5.19 6.87-1.113 7.823-4.308.953 3.195 2.05 9.271 7.733 4.308 4.267-4.308 1.172-6.498-2.74-7.078a8.741 8.741 0 0 1-.415-.056c.14.017.279.036.415.056 2.67.297 5.568-.628 6.383-3.364.246-.828.624-5.79.624-6.478 0-.69-.139-1.861-.902-2.206-.659-.298-1.664-.62-4.3 1.24C16.046 4.748 13.087 8.687 12 10.8Z" />
          </IconLink>
          <IconLink href={FACEBOOK_URL} label={t('footer.facebook')}>
            <path fill="currentColor" d="M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z" />
          </IconLink>
          <IconLink href={WEBSITE_URL} label={t('footer.website')}>
            <g fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="10" />
              <line x1="2" y1="12" x2="22" y2="12" />
              <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
            </g>
          </IconLink>
        </div>
      </div>
    </footer>
  )
}
