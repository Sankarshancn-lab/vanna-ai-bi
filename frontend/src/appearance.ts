export type Theme = 'dark' | 'light'
type ReadStorage = Pick<Storage, 'getItem'>
type WriteStorage = Pick<Storage, 'setItem'>
const key = 'si-theme'

export function readTheme(storage: ReadStorage): Theme {
  try { return storage.getItem(key) === 'light' ? 'light' : 'dark' }
  catch { return 'dark' }
}

export function saveTheme(storage: WriteStorage, theme: Theme): void {
  try { storage.setItem(key, theme) }
  catch { /* The UI still switches theme if persistence is unavailable. */ }
}

export function nextTheme(theme: Theme): Theme {
  return theme === 'dark' ? 'light' : 'dark'
}
