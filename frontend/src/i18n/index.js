/** Interface translations. English is the reference; every key must exist in en.js. */
import en from './en'
import fr from './fr'

const DICTIONARIES = { en, fr }
const LOCALES = { en: 'en-GB', fr: 'fr-FR' }
// Until the settings arrive (or when they cannot: an expired session), the computer's language.
let current = (typeof navigator !== 'undefined' && navigator.language?.slice(0, 2)) in DICTIONARIES ? navigator.language.slice(0, 2) : 'en'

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
