import type { ReactNode } from 'react'

// The pieces the settings page and its panels share: the look of a card, a check and a choice of cards.

export const hintClass = 'text-xs text-zinc-500 dark:text-zinc-400'
export const btnPrimary = 'px-6 py-2.5 text-sm bg-blue-600 text-white rounded-xl hover:bg-blue-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed'
export const outlineBtn = 'inline-flex items-center justify-center px-4 py-2 text-sm rounded-xl bg-zinc-100 dark:bg-zinc-800 text-zinc-800 dark:text-zinc-200 hover:bg-zinc-200 dark:hover:bg-zinc-700 transition-colors disabled:opacity-50'

/** A card of settings of its own, with its title and what it is for. */
export function GroupCard({ title, description, children }: { title: string; description?: ReactNode; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/60 px-6 py-5 space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">{title}</h2>
        {description && <p className={`${hintClass} mt-1 leading-relaxed max-w-prose`}>{description}</p>}
      </div>
      {children}
    </section>
  )
}

export function CheckOption({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-3 cursor-pointer py-1">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="w-5 h-5 rounded-md accent-blue-600 cursor-pointer" />
      <span className="text-base text-zinc-800 dark:text-zinc-200">{label}</span>
    </label>
  )
}

export function CheckOptionWithHint({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div>
      <CheckOption label={label} checked={checked} onChange={onChange} />
      <p className={`${hintClass} ml-8`}>{hint}</p>
    </div>
  )
}

/** The options of a choice, as cards: the one chosen has the blue border. */
export function RadioCards<T extends string>({ label, value, options, onChange }: {
  label: string; value: T; options: { value: T; label: string; hint: string }[]; onChange: (v: T) => void
}) {
  return (
    <div role="radiogroup" aria-label={label} className="grid grid-cols-1 sm:grid-cols-2 gap-3"
         onKeyDown={(e) => {
           // one stop of the Tab in the group, and the arrows move the choice, as radios do
           const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0
           if (!step) return
           e.preventDefault()
           const next = (options.findIndex((o) => o.value === value) + step + options.length) % options.length
           onChange(options[next].value)
           e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]')[next]?.focus()
         }}>
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={value === o.value} tabIndex={value === o.value ? 0 : -1} onClick={() => onChange(o.value)}
                className={`text-left rounded-xl px-4 py-3 border transition-colors ${value === o.value ? 'border-blue-500 bg-blue-50 dark:bg-blue-950/40' : 'border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800'}`}>
          <span className="block text-sm font-semibold text-zinc-900 dark:text-zinc-100">{o.label}</span>
          <span className={`block ${hintClass}`}>{o.hint}</span>
        </button>
      ))}
    </div>
  )
}
