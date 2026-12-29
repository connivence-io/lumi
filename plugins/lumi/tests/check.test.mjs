import assert from 'node:assert/strict'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { after, test } from 'node:test'

import { bundle, outFile } from '../scripts/bundle.mjs'
import { checkBuiltFile, MAX_BYTES } from '../scripts/check.mjs'

const dir = mkdtempSync(path.join(tmpdir(), 'lumi-check-'))

after(() => rmSync(dir, { recursive: true, force: true }))

async function failuresOf(name, text, expected) {
  const file = path.join(dir, name)

  writeFileSync(file, text)

  return checkBuiltFile(file, expected)
}

const GOOD = `import { host } from '@hermes/plugin-sdk'
import { useState } from 'react'
import { jsx } from 'react/jsx-runtime'
export default { id: 'x', register() { return [host, useState, jsx] } }
`

test('the committed desktop/plugin.js passes', async () => {
  assert.deepEqual(await checkBuiltFile(outFile, await bundle()), [])
})

test('a file with only the three externals passes', async () => {
  assert.deepEqual(await failuresOf('good.js', GOOD, GOOD), [])
})

test('any other import fails: static, side-effect, re-export, dynamic, require', async () => {
  for (const [line, specifier] of [
    ["import x from 'lodash'", 'lodash'],
    ["import 'https://example.test/x.js'", 'https://example.test/x.js'],
    ["export * from './sibling.js'", './sibling.js'],
    ["import { jsxDEV } from 'react/jsx-dev-runtime'", 'react/jsx-dev-runtime'],
    ["const later = import('react-dom')", 'react-dom'],
    ["const old = require('fs')", 'fs']
  ]) {
    const failures = await failuresOf('bad.js', `${GOOD}${line}\n`)

    assert.ok(
      failures.some(failure => failure.includes(specifier)),
      `${line} -> ${JSON.stringify(failures)}`
    )
  }
})

test('a computed dynamic import fails', async () => {
  const failures = await failuresOf('computed.js', `${GOOD}const name = 'x'\nconst later = import(name)\n`)

  assert.ok(failures.some(failure => failure.includes('dynamic import()')), JSON.stringify(failures))
})

test('JSX syntax fails', async () => {
  const failures = await failuresOf('jsx.js', `${GOOD}export const view = <div>hello</div>\n`)

  assert.equal(failures.length, 1)
  assert.match(failures[0], /not plain JavaScript/)
})

test('a file that differs from what the sources build fails as stale', async () => {
  const failures = await failuresOf('stale.js', GOOD, `${GOOD}// newer\n`)

  assert.deepEqual(failures, ['stale: differs from what the sources build now (run npm run build and commit)'])
})

test('a file larger than the host reads fails, at the host limit of 16 MB', async () => {
  assert.equal(MAX_BYTES, 16 * 1024 * 1024)

  const size = Buffer.byteLength(GOOD)
  const file = path.join(dir, 'large.js')

  writeFileSync(file, GOOD)

  assert.deepEqual(await checkBuiltFile(file, GOOD, size), [])
  assert.deepEqual(await checkBuiltFile(file, GOOD, size - 1), [
    `too large: ${size} bytes (the host reads at most ${size - 1})`
  ])
})

test('a missing file fails', async () => {
  const failures = await checkBuiltFile(path.join(dir, 'absent.js'), GOOD)

  assert.equal(failures.length, 1)
  assert.match(failures[0], /^missing:/)
})
