import assert from 'node:assert/strict'
import test from 'node:test'
import {
  activateSession, activeSessionId, authorizedFetch, canAnalyze, canManageUsers,
  getSession, historyScopeKey, login, parseSession, parseUser,
} from '../src/features/auth/client.ts'

const user = { id: 'id', username: 'owner', display_name: 'Owner', role: 'admin',
  active: true, must_change_password: false, created_at: 100 }
const session = { user, session_id: 'test-session', csrf_token: 'a'.repeat(43),
  expires_at: 1000, idle_expires_at: 900 }

test('identity data is validated, and password-change and inactive flags deny privileges', () => {
  assert.deepEqual(parseSession(session), session)
  assert.throws(() => parseSession({ ...session, csrf_token: 'bad' }))
  assert.throws(() => parseSession({ ...session, idle_expires_at: 1001 }))
  assert.throws(() => parseUser({ ...user, role: 'invented' }))
  assert.equal(canAnalyze(user), true)
  assert.equal(canAnalyze({ ...user, role: 'analyst' }), true)
  assert.equal(canAnalyze({ ...user, role: 'viewer' }), false)
  assert.equal(canManageUsers({ ...user, role: 'analyst' }), false)
  assert.equal(canManageUsers({ ...user, must_change_password: true }), false)
  assert.equal(canAnalyze({ ...user, active: false }), false)
})

test('only local API endpoints receive memory-only CSRF for mutations, and redirects are blocked', async t => {
  t.after(() => activateSession(null))
  activateSession(session)
  const calls = []
  const f = t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([url, init])
    return new Response('{}', { status: 200 })
  })
  await authorizedFetch('/api/v1/analytics/overview')
  await authorizedFetch('/api/v1/analyst/query', { method: 'POST' })
  assert.equal(calls[0][1].headers.get('X-CSRF-Token'), null)
  assert.equal(calls[1][1].headers.get('X-CSRF-Token'), session.csrf_token)
  assert.equal(calls[1][1].credentials, 'same-origin')
  assert.equal(calls[1][1].redirect, 'error')
  await assert.rejects(authorizedFetch('https://evil.example/api/v1/query'))
  await assert.rejects(authorizedFetch('/api/v1/../../other'))
  assert.equal(f.mock.callCount(), 2)
})

test('a delayed unauthorized response must not erase a newer identity', async t => {
  t.after(() => activateSession(null))
  activateSession(session)
  let respond
  t.mock.method(globalThis, 'fetch', () => new Promise(resolve => { respond = resolve }))
  const pending = authorizedFetch('/api/v1/analytics/overview')
  activateSession({ ...session, session_id: 'new-session' })
  respond(new Response('{}', { status: 401 }))
  await pending
  assert.equal(activeSessionId(), 'new-session')
})

test('401 revokes active client identity and clears old tab histories', async t => {
  const values = new Map([
    ['metricloom.analyst.session.legacy', 'old data'],
    [historyScopeKey(session.session_id), 'private result'],
    ['other-setting', 'keep'],
  ])
  const old = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage')
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    get length() { return values.size }, key: i => [...values.keys()][i],
    removeItem: k => values.delete(k),
  } })
  t.after(() => {
    activateSession(null)
    if (old) Object.defineProperty(globalThis, 'sessionStorage', old)
    else delete globalThis.sessionStorage
  })
  activateSession(session)
  assert.equal(values.has('metricloom.analyst.session.legacy'), false)
  assert.equal(values.has(historyScopeKey(session.session_id)), true)
  t.mock.method(globalThis, 'fetch', async () => new Response('{}', { status: 401 }))
  await authorizedFetch('/api/v1/analytics/overview')
  assert.equal(activeSessionId(), null)
  assert.deepEqual([...values.keys()], ['other-setting'])
})

test('login sends only credentials and request marker; failed session lookup is not success', async t => {
  const calls = []
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    calls.push([url, init])
    return url.endsWith('/login')
      ? new Response(JSON.stringify(session), { status: 200 })
      : new Response('{}', { status: 401 })
  })
  assert.deepEqual(await login('owner', 'test-only-password'), session)
  assert.deepEqual(JSON.parse(calls[0][1].body), { username: 'owner', password: 'test-only-password' })
  assert.equal(calls[0][1].headers['X-MetricLoom-Request'], '1')
  assert.equal(await getSession(), null)
  assert.equal(activeSessionId(), null)
})
