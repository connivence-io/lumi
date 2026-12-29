// npm run check: is desktop/plugin.js a file the Hermes loader accepts, and is
// it what the sources build today? Exits 1 with one line per failure.
import { build, transform } from 'esbuild'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

import { bundle, EXTERNALS, outFile, root } from './bundle.mjs'

// The host reads plugin.js whole or not at all: 16 MB, in hermes-agent v0.23.2 at
// apps/desktop/electron/main.ts (PLUGIN_SOURCE_MAX_BYTES) and, for the Webapp,
// hermes_cli/web_routers/desktop_plugins.py. The 64 MB limit is the desktop/ tree's.
export const MAX_BYTES = 16 * 1024 * 1024

/** Every specifier the file imports, by any form esbuild knows. */
async function importedSpecifiers(file) {
  const found = []

  await build({
    entryPoints: [file],
    bundle: true,
    write: false,
    format: 'esm',
    logLevel: 'silent',
    plugins: [
      {
        name: 'record-imports',
        setup(b) {
          b.onResolve({ filter: /.*/ }, args => {
            if (args.kind === 'entry-point') {
              return null
            }

            found.push({ specifier: args.path, kind: args.kind })

            return { path: args.path, external: true }
          })
        }
      }
    ]
  })

  return found
}

/** Failures of one built file. `expected` is the text the sources build now. */
export async function checkBuiltFile(file, expected, maxBytes = MAX_BYTES) {
  const failures = []

  if (!existsSync(file)) {
    return [`missing: ${path.relative(root, file)} (run npm run build)`]
  }

  const text = readFileSync(file, 'utf8')

  // 1. Plain ESM: JSX in a .js file is a syntax error for the loader and for esbuild's js loader.
  try {
    await transform(text, { loader: 'js', format: 'esm' })
  } catch (error) {
    const first = error.errors?.[0]
    const where = first?.location ? ` (line ${first.location.line})` : ''

    return [`not plain JavaScript, JSX or a syntax error${where}: ${first?.text ?? error.message}`]
  }

  // 2. Only the three specifiers the loader resolves.
  for (const { specifier, kind } of await importedSpecifiers(file)) {
    if (!EXTERNALS.includes(specifier)) {
      failures.push(`imports "${specifier}" (${kind}); only ${EXTERNALS.join(', ')} resolve in a plugin`)
    }
  }

  // A computed import() or a require() is never one of the three.
  for (const [label, pattern] of [
    ['dynamic import()', /\bimport\s*\(/],
    ['require()', /\brequire\s*\(/]
  ]) {
    const line = text.split('\n').findIndex(l => pattern.test(l))

    if (line !== -1) {
      failures.push(`uses ${label} at line ${line + 1}`)
    }
  }

  // 3. Fresh: byte-equal to what the sources build now.
  if (expected !== undefined && text !== expected) {
    failures.push('stale: differs from what the sources build now (run npm run build and commit)')
  }

  if (Buffer.byteLength(text) > maxBytes) {
    failures.push(`too large: ${Buffer.byteLength(text)} bytes (the host reads at most ${maxBytes})`)
  }

  return failures
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const failures = await checkBuiltFile(outFile, await bundle())
  const name = path.relative(root, outFile)

  if (failures.length) {
    for (const failure of failures) {
      console.error(`FAIL ${name}: ${failure}`)
    }

    process.exit(1)
  }

  const bytes = Buffer.byteLength(readFileSync(outFile))

  console.log(`ok ${name}: plain ESM, imports only ${EXTERNALS.join(', ')}, fresh, ${bytes} bytes`)
}
