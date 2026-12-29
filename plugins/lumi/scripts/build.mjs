// npm run build: desktop-src/ -> desktop/plugin.js (one ESM file, committed).
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'

import { bundle, outFile, root } from './bundle.mjs'

const text = await bundle()

mkdirSync(path.dirname(outFile), { recursive: true })
writeFileSync(outFile, text)
console.log(`built ${path.relative(root, outFile)} (${Buffer.byteLength(text)} bytes)`)
