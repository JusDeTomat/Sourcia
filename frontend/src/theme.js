/** Thème Clair / Sombre / Système, mémorisé sur l'ordinateur. */
const KEY = 'docpme-theme'
const media = window.matchMedia('(prefers-color-scheme: dark)')

export function getTheme() {
  try {
    return localStorage.getItem(KEY) || 'system'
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
