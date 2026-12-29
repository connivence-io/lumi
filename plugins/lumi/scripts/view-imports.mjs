// SPEC section 6, checked from the host's side: the views this plugin bundles
// (packages/workspace-ui/src) import UI from @lumi/kit, data hooks from
// @lumi/query, types and pure helpers from @lumi/client, and React. Nothing of
// Hermes, no router, no database SDK.
//
// The rule itself lives with the views. It takes the TypeScript module as an
// argument, so it runs with this package's copy: from a clean checkout of the
// plugin, packages/workspace-ui has nothing installed.
import ts from 'typescript'

import { ALLOWED, importViolations, srcDir } from '../../../packages/workspace-ui/scripts/import-rule.mjs'

export const VIEW_ALLOWED = ALLOWED
export const viewsDir = srcDir

/** `[{ file, specifier }]` for every import under `dir` the rule refuses. */
export function viewImportViolations(dir = viewsDir) {
  return importViolations(ts, dir)
}
