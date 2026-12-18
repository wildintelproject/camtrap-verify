import { describe, expect, it } from 'vitest'
import de from './de.json'
import en from './en.json'
import es from './es.json'
import pl from './pl.json'

/** Every text by its path (`settings.save`); a list is one text, and the plural forms of a language (`_few`, `_many`…) are one. */
function paths(tree: unknown, prefix = ''): string[] {
  if (Array.isArray(tree)) return [`${prefix.slice(0, -1)}[${tree.length}]`]      // a list must have as many items in every language
  if (typeof tree !== 'object' || tree === null) return [prefix.slice(0, -1)]
  return Object.entries(tree).flatMap(([key, value]) => paths(value, `${prefix}${key.replace(/_(zero|one|two|few|many|other)$/, '')}.`))
}

const keys = (tree: unknown) => [...new Set(paths(tree))].sort()

describe('the four languages', () => {
  const english = keys(en)
  it.each([['es', es], ['de', de], ['pl', pl]] as const)('%s has every text English has, and nothing else', (_name, tree) => {
    const own = keys(tree)
    expect(english.filter((k) => !own.includes(k))).toEqual([])
    expect(own.filter((k) => !english.includes(k))).toEqual([])
  })
})
