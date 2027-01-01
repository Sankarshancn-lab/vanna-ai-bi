import assert from 'node:assert/strict'
import test from 'node:test'
import { nextTheme, readTheme, saveTheme } from '../src/appearance.ts'

test('only known themes are restored and default remains dark', () => {
  for (const saved of [null, 'unexpected', 'dark']) assert.equal(readTheme({getItem: () => saved}), 'dark')
  assert.equal(readTheme({getItem: () => 'light'}), 'light')
})

test('theme uses the existing preference key and persists both directions', () => {
  const store = new Map()
  const storage = {getItem: key => store.get(key), setItem: (key,value) => store.set(key,value)}
  saveTheme(storage, nextTheme(readTheme(storage)))
  assert.equal(store.get('si-theme'), 'light')
  saveTheme(storage, nextTheme(readTheme(storage)))
  assert.equal(store.get('si-theme'), 'dark')
})

test('blocked storage does not prevent display or theme switching', () => {
  const fail = () => { throw new Error('storage unavailable') }
  assert.equal(readTheme({getItem: fail}), 'dark')
  assert.doesNotThrow(() => saveTheme({setItem: fail}, 'light'))
  assert.equal(nextTheme('dark'), 'light')
})
