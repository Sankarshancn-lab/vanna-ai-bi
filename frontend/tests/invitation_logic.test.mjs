import test from 'node:test'
import assert from 'node:assert/strict'
import { registerWithInvitation, getInvitations, issueInvitation } from '../src/features/auth/invitationClient.ts'
import { activateSession } from '../src/features/auth/client.ts'
const code='a'.repeat(43)
const invite={id:'id',username:'test',work_email:'test@acme.com',display_name:'Test',role:'viewer',created_at:100,expires_at:86500,status:'pending'}
const session={user:{id:'owner',username:'owner',display_name:'Admin',role:'admin',active:true,must_change_password:false,created_at:1},session_id:'current',csrf_token:'z'.repeat(43),expires_at:1000,idle_expires_at:900}
test('registration sends only invitation and chosen password to local API, no permissions',async t=>{
  let call
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    call={url,init}
    return new Response(JSON.stringify({username:'test',work_email:'test@acme.com'}),{status:201})
  })
  assert.deepEqual(await registerWithInvitation(code,'long-test-password'),{username:'test',work_email:'test@acme.com'})
  assert.equal(call.url,'/api/v1/auth/register')
  assert.equal(call.init.redirect,'error')
  assert.equal(call.init.credentials,'same-origin')
  assert.equal(call.init.headers['X-MetricLoom-Request'],'1')
  assert.deepEqual(JSON.parse(call.init.body),{invite_code:code,password:'long-test-password'})
})
test('invite metadata parsing strips secrets and rejects fabricated role',async t=>{
  let response=[{...invite,invite_code:code}]
  t.mock.method(globalThis,'fetch',async()=>new Response(JSON.stringify(response),{status:200}))
  assert.deepEqual(await getInvitations(),[invite])
  response=[{...invite,role:'admin'}]
  await assert.rejects(getInvitations(),{code:'invalid_response'})
})
test('admin creation sends assigned role with CSRF and code is returned exactly once',async t=>{
  activateSession(session); t.after(()=>activateSession(null))
  let call
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    call={url,init};return new Response(JSON.stringify({...invite,invite_code:code}),{status:201})
  })
  const result=await issueInvitation({username:'test',work_email:'test@acme.com',display_name:'Test',role:'viewer'})
  assert.deepEqual(result,{invitation:invite,code})
  assert.equal(call.init.headers.get('X-CSRF-Token'),session.csrf_token)
})
