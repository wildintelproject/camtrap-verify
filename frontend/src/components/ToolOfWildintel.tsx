import { useTranslation } from 'react-i18next'
import { WEBSITE_URL } from './Footer'
import { WildintelWordmark } from './WildintelMark'

/** "A tool of the WildINTEL project", with the project's ring and name, as a link to its website. */
export default function ToolOfWildintel({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  return (
    <a href={WEBSITE_URL} target="_blank" rel="noopener noreferrer" title={t('footer.website')}
       className={`flex items-center gap-3 text-sm text-zinc-500 dark:text-zinc-400 no-underline hover:text-zinc-900 dark:hover:text-zinc-100 transition-colors ${className}`}>
      <span>{t('welcome.tool_of_pre')}</span><WildintelWordmark size={20} /><span>{t('welcome.tool_of_post')}</span>
    </a>
  )
}
