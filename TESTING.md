# Test baseline

Baseline measured by the 2026-12-18 preflight on the review-02 candidate: **471 tests passed, 5 skipped**.

| Suite | Passed |
| --- | ---: |
| lumi-router classify | 5 |
| lumi-client | 124 |
| plugin JS | 16 |
| plugin Python | 142 |
| lumi-tools | 157 |
| workspace-ui | 27 |

The 5 skipped tests require a full Hermes install (`hermes_cli.config`, `hermes_cli.plugin_events`) or the private repository checkout (`packages/lumi-mcp`). Re-run from the repository root after installing the dependencies described in `README.md`; compare the pass/skip counts and explain any difference in your pull request. Use only synthetic fixtures.
