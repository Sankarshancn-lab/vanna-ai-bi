import test from 'node:test'
import assert from 'node:assert/strict'
import { beginLogin, isChallenge, login, verifyFactor, AuthError } from '../src/features/auth/client.ts'
import { validIdentifier, normalizedIdentifier, isPersonalEmail, timerText, passwordStrength, discoverDomain, getMethods } from '../src/features/auth/portalModel.ts'
const challenge = {status:'mfa_required', challenge_id:'a'.repeat(43),expires_at:1800000300,trust_available:false}
const session = {user:{id:'owner',username:'owner',display_name:'Owner',role:'admin',active:true,must_change_password:false,created_at:100,work_email:'owner@acme.com'},session_id:'verified',csrf_token:'a'.repeat(43),expires_at:2000,idle_expires_at:1900}
test('work email, local username, personal domain guardrails and countdown', () => {
  assert.equal(normalizedIdentifier(' Owner@ACME.COM '),'owner@acme.com')
  assert.equal(validIdentifier('owner@acme.com','email'),true)
  assert.equal(validIdentifier('owner@acme','email'),false)
  assert.equal(validIdentifier('a..b@acme.com','email'),false)
  assert.equal(validIdentifier('owner','username'),true)
  assert.equal(validIdentifier('owner@acme.com','username'),false)
  assert.equal(isPersonalEmail('User@GMAIL.COM'),true)
  assert.equal(isPersonalEmail('user@acme.com'),false)
  assert.equal(timerText(59),'00:59')
  assert.equal(timerText(301),'05:01')
  assert.equal(passwordStrength('short').level,1)
  assert.equal(passwordStrength('a'.repeat(30)).level,2)
})
test('MFA challenge never masquerades as a signed-in session', async t => {
  t.mock.method(globalThis,'fetch',async () => new Response(JSON.stringify(challenge),{status:202}))
  const result = await beginLogin('owner','password')
  assert.equal(isChallenge(result),true)
  assert.equal(result.challenge_id,challenge.challenge_id)
  await assert.rejects(login('owner','password'),{code:'mfa_required'})
})
test('verify submits challenge and code only, requires a validated session', async t => {
  let call
  t.mock.method(globalThis,'fetch',async (url,init) => {call={url,init};return new Response(JSON.stringify(session),{status:200})})
  assert.deepEqual(await verifyFactor(challenge.challenge_id,'123456',false,false),session)
  assert.equal(call.url,'/api/v1/auth/mfa/verify')
  assert.equal(call.init.credentials,'same-origin')
  assert.equal(call.init.redirect,'error')
  assert.deepEqual(JSON.parse(call.init.body),{challenge_id:challenge.challenge_id,code:'123456',recovery:false,trust_device:false})
})
test('discovery checks the domain and fails closed on malformed or unconfigured provider status',async t => {
  t.mock.method(globalThis,'fetch',async (url) => new Response(JSON.stringify(url.endsWith('/discover')?{domain:'acme.com',mode:'sso_required',sso_available:false}:{enterprise_only:true,username_allowed:false,providers:[{id:'entra',available:false}]}),{status:200}))
  assert.equal((await discoverDomain('owner@acme.com')).mode,'sso_required')
  assert.equal((await getMethods()).username_allowed,false)
  await assert.rejects(discoverDomain('owner@other.com'),{code:'invalid_response'})
})
test('rate limit countdown uses actual Retry-After',async t=>{
  t.mock.method(globalThis,'fetch',async()=>new Response(JSON.stringify({detail:{code:'login_throttled',message:'Too many login attempts.'}}),{status:429,headers:{'Retry-After':'59'}}))
  await assert.rejects(beginLogin('owner','password'),err=>err instanceof AuthError && err.retryAfter===59)
})
