import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { test } from 'node:test'
import { fileURLToPath } from 'node:url'

import { ALIASES } from '../scripts/bundle.mjs'
import { viewImportViolations, viewsDir } from '../scripts/view-imports.mjs'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

test('the views this plugin bundles follow the import rule of SPEC section 6', () => {
  assert.equal(path.relative(root, viewsDir), path.join('..', '..', 'packages', 'workspace-ui', 'src'))
  assert.deepEqual(viewImportViolations(), [])
})

test('the rule refuses the SDK, a type-only SDK import, a package and a path out of the views', () => {
  const dir = mkdtempSync(path.join(tmpdir(), 'lumi-views-'))

  try {
    mkdirSync(path.join(dir, 'nested'))
    writeFileSync(
      path.join(dir, 'ok.tsx'),
      "import { Button } from '@lumi/kit'\nimport type { LumiRecord } from '@lumi/client'\nimport { useState } from 'react'\nimport './nested/a'\n"
    )
    writeFileSync(path.join(dir, 'sdk.tsx'), "import { Button } from '@hermes/plugin-sdk'\n")
    writeFileSync(path.join(dir, 'sdk-type.ts'), "import type { PluginContext } from '@hermes/plugin-sdk'\n")
    writeFileSync(path.join(dir, 'nested', 'a.ts'), "import { x } from '../../host/navigation'\nexport * from 'react-router'\n")

    assert.deepEqual(
      viewImportViolations(dir)
        .map(({ file, specifier }) => `${file}: ${specifier}`)
        .sort(),
      [
        'nested/a.ts: ../../host/navigation',
        'nested/a.ts: react-router',
        'sdk-type.ts: @hermes/plugin-sdk',
        'sdk.tsx: @hermes/plugin-sdk'
      ]
    )
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
})

test('the spine client is gone, and every alias of the bundle leads to a source file in this repository', () => {
  assert.equal(existsSync(path.join(root, 'desktop-src', 'lumi')), false)
  assert.equal(existsSync(path.join(root, 'desktop-src', 'views')), false)

  for (const [specifier, target] of Object.entries(ALIASES)) {
    assert.ok(existsSync(target), `${specifier} -> ${target}`)
    assert.ok(!target.includes('node_modules'), `${specifier} is taken from sources, not from an installed package`)
  }
})
