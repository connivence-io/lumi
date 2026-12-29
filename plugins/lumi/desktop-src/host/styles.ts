import type { PluginContext } from '@hermes/plugin-sdk'
import { viewCss } from '@lumi/workspace-ui'

import { tokens } from './kit'

/** The styling recipe: one `<style>` element for the whole plugin, removed in
 *  `ctx.onDispose`, so disabling the plugin leaves nothing behind. The same
 *  recipe as upstream's own Radio plugin. Reasons in FINDINGS.md, question 2. */
export function mountStyles(ctx: Pick<PluginContext, 'onDispose'>): void {
  const style = document.createElement('style')

  style.dataset.plugin = 'lumi'
  style.textContent = viewCss(tokens)
  document.head.append(style)
  ctx.onDispose(() => style.remove())
}
