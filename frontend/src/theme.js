/** Light / Dark / System theme, remembered on the computer. */
const KEY = 'sourcia-theme'
const media = window.matchMedia('(prefers-color-scheme: dark)')

export function getTheme() {
  try {
    return localStorage.getItem(KEY) || localStorage.getItem('docpme-theme') || 'system' // former app name
  } catch {
    return 'system'
  }
}

export function applyTheme(theme = getTheme()) {
  const dark = theme === 'dark' || (theme === 'system' && media.matches)
  document.documentElement.classList.toggle('dark', dark)
}

export function setTheme(theme) {
  try {
    localStorage.setItem(KEY, theme)
  } catch {}
  applyTheme(theme)
}

media.addEventListener('change', () => applyTheme())
applyTheme()
