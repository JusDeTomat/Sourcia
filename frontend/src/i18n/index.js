/** Interface translations. English is the reference; every key must exist in en.js. */
import en from './en'
import fr from './fr'

const DICTIONARIES = { en, fr }
const LOCALES = { en: 'en-GB', fr: 'fr-FR' }
let current = 'en'

export function setLanguage(language) {
  current = DICTIONARIES[language] ? language : 'en'
  document.documentElement.lang = current
}

export const language = () => current
export const locale = () => LOCALES[current]

/** t('key', { name: 'x' }) — `{name}` placeholders; `key_one` / `key_other` for plurals when `count` is given. */
export function t(key, values = {}) {
  const dict = DICTIONARIES[current]
  let k = key
  if (typeof values.count === 'number') {
    const plural = new Intl.PluralRules(LOCALES[current]).select(values.count)
    k = `${key}_${plural === 'one' ? 'one' : 'other'}`
  }
  const text = dict[k] ?? en[k] ?? dict[key] ?? en[key] ?? key
  return text.replace(/\{(\w+)\}/g, (_, name) => (values[name] ?? `{${name}}`))
}
