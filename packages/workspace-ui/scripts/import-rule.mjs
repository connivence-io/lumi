// Modified for the standalone source preview; see CHANGES.md.
// the original interface specification section 6, as a check: what a file under src/ may import.
// UI from @lumi/kit, data hooks from @lumi/query, types and pure helpers from
// @lumi/client, React, and files inside src/. Nothing of a host: no Hermes
// SDK, no router, no database SDK, no other package at all.
//
// The TypeScript module is an argument, so a host's own test can run the rule
// with the copy it has installed (plugins/lumi/scripts/view-imports.mjs).
import { readdirSync, readFileSync, statSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const srcDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../src')

export const ALLOWED = [
  '@lumi/kit',
  '@lumi/query',
  '@lumi/client',
  // The contract itself, named this way inside the ambient declarations of src/host/aliases.d.ts.
  '@lumi/workspace-ui/host',
  'react',
  'react/jsx-runtime'
]

function sourceFiles(dir) {
  return readdirSync(dir).flatMap(name => {
    const full = path.join(dir, name)

    if (statSync(full).isDirectory()) {
      return sourceFiles(full)
    }

    return /\.tsx?$/.test(name) ? [full] : []
  })
}

/**
 * `[{ file, specifier }]` for every import under `dir` the rule refuses.
 * Type-only imports count: a type from an SDK ties a view to that host too.
 */
export function importViolations(ts, dir = srcDir) {
  const violations = []

  for (const file of sourceFiles(dir)) {
    const { importedFiles } = ts.preProcessFile(readFileSync(file, 'utf8'), true, true)

    for (const { fileName: specifier } of importedFiles) {
      const relative = specifier.startsWith('.')
      const inside = relative && !path.relative(dir, path.resolve(path.dirname(file), specifier)).startsWith('..')

      if (!ALLOWED.includes(specifier) && !inside) {
        violations.push({ file: path.relative(dir, file), specifier })
      }
    }
  }

  return violations
}
