// @vitest-environment node
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import ts from 'typescript'
import { describe, expect, it } from 'vitest'

import { importViolations } from '../scripts/import-rule.mjs'

describe('SPEC section 6 import rule', () => {
  it('holds for every file under src/', () => {
    expect(importViolations(ts)).toEqual([])
  })

  it('refuses the Hermes SDK, a type-only SDK import, a router, a database SDK and a path out of src/', () => {
    const dir = mkdtempSync(path.join(tmpdir(), 'lumi-import-rule-'))

    try {
      mkdirSync(path.join(dir, 'nested'))
      writeFileSync(
        path.join(dir, 'ok.tsx'),
        "import { Button } from '@lumi/kit'\nimport { useQuery } from '@lumi/query'\nimport type { LumiRecord } from '@lumi/client'\nimport { useState } from 'react'\nimport './nested/a'\n"
      )
      writeFileSync(path.join(dir, 'sdk.tsx'), "import { Button } from '@hermes/plugin-sdk'\n")
      writeFileSync(path.join(dir, 'sdk-type.ts'), "import type { PluginContext } from '@hermes/plugin-sdk'\n")
      writeFileSync(path.join(dir, 'db.ts'), "import { createClient } from '@supabase/supabase-js'\nconst later = import('@electric-sql/pglite')\n")
      writeFileSync(
        path.join(dir, 'nested', 'a.ts'),
        "import { x } from '../../host/navigation'\nexport * from 'react-router'\nexport * from '@tanstack/react-query'\n"
      )

      expect(
        importViolations(ts, dir)
          .map(({ file, specifier }) => `${file}: ${specifier}`)
          .sort()
      ).toEqual([
        'db.ts: @electric-sql/pglite',
        'db.ts: @supabase/supabase-js',
        'nested/a.ts: ../../host/navigation',
        'nested/a.ts: @tanstack/react-query',
        'nested/a.ts: react-router',
        'sdk-type.ts: @hermes/plugin-sdk',
        'sdk.tsx: @hermes/plugin-sdk'
      ])
    } finally {
      rmSync(dir, { recursive: true, force: true })
    }
  })
})
