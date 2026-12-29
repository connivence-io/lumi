// host/rest-error.ts is TypeScript with no import: build it with the bundle's
// own esbuild and test what a failed `ctx.rest` call is made to say.
import assert from 'node:assert/strict'
import path from 'node:path'
import { test } from 'node:test'
import { build } from 'esbuild'

import { root } from '../scripts/bundle.mjs'

const result = await build({
  absWorkingDir: root,
  entryPoints: [path.join('desktop-src', 'host', 'rest-error.ts')],
  bundle: true,
  write: false,
  format: 'esm',
  logLevel: 'silent'
})

const { coreFailureMessage, isCoreEnvelope, readRestFailure } = await import(
  `data:text/javascript;base64,${Buffer.from(result.outputFiles[0].text).toString('base64')}`
)

test('the Webapp error text `<status>: <body>` is read as a status and the route\'s own words', () => {
  assert.deepEqual(readRestFailure(new Error('503: {"detail":"Lumi is not configured: LUMI_CORE_URL is missing"}')), {
    status: 503,
    detail: 'Lumi is not configured: LUMI_CORE_URL is missing'
  })
  assert.deepEqual(readRestFailure(new Error('422: {"detail":[{"msg":"Field required","loc":["body","method"]}]}')), {
    status: 422,
    detail: 'Field required'
  })
  assert.deepEqual(readRestFailure(new Error('502: Bad Gateway')), { status: 502, detail: 'Bad Gateway' })
  assert.deepEqual(readRestFailure(new Error('Failed to fetch')), { status: null, detail: 'Failed to fetch' })
  assert.deepEqual(readRestFailure(undefined), { status: null, detail: '' })
})

test('a gateway without the /core route is an older backend half, said in words', () => {
  for (const text of ['404: {"detail":"Not Found"}', '405: {"detail":"Method Not Allowed"}']) {
    assert.match(coreFailureMessage(new Error(text)), /no \/core route: the backend half must be updated/)
  }
})

test('a plugin that is not enabled is the backend being off, not an older backend', () => {
  assert.match(coreFailureMessage(new Error('404: {"detail":"Plugin not found"}')), /backend is off/)
})

test('what the route refused is shown as the route said it', () => {
  assert.equal(
    coreFailureMessage(new Error('400: {"detail":"request outside the allowed list: DELETE workspace_records"}')),
    'request outside the allowed list: DELETE workspace_records (400)'
  )
  assert.equal(coreFailureMessage(new Error('Failed to fetch')), 'Failed to fetch')
  assert.equal(coreFailureMessage(new Error('500: ')), 'The Lumi backend answered 500.')
  assert.equal(coreFailureMessage(null), 'The Lumi backend did not answer.')
})

test('only `{status, data, headers}` is a /core answer', () => {
  assert.equal(isCoreEnvelope({ status: 200, data: [], headers: { 'content-range': '0-0/1' } }), true)
  assert.equal(isCoreEnvelope({ status: 404, data: null }), true)

  for (const other of [null, undefined, 'ok', [], {}, { status: '200' }, { objects: [] }]) {
    assert.equal(isCoreEnvelope(other), false)
  }
})
