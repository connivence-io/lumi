import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitest/config'

const at = (path: string) => fileURLToPath(new URL(path, import.meta.url))

export default defineConfig({
  resolve: {
    // The same aliases a host's bundler sets: the views and the client come
    // from their sources, the kit and the query hooks from this host's files.
    alias: [
      { find: '@lumi/kit', replacement: at('./test/host/kit.tsx') },
      { find: '@lumi/query', replacement: at('./test/host/query.ts') },
      { find: '@lumi/workspace-ui/host', replacement: at('./src/host/contract.ts') },
      { find: '@lumi/workspace-ui', replacement: at('./src/index.ts') },
      { find: '@lumi/client', replacement: at('../lumi-client/src/index.ts') },
      // The PGlite support files live under packages/lumi-client: they get this package's copy.
      { find: '@electric-sql/pglite', replacement: at('./node_modules/@electric-sql/pglite/dist/index.js') }
    ],
    dedupe: ['react', 'react-dom']
  },
  test: {
    environment: 'jsdom',
    include: ['test/**/*.test.ts', 'test/**/*.test.tsx'],
    testTimeout: 60_000,
    hookTimeout: 120_000
  }
})
