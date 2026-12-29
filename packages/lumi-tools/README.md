# Workspace tools

`src/lumi_tools` provides the Python client and tool handlers described by the generated contract in the repository root. The test fixture starts an in-memory stand-in on loopback, never a persistent database. See the root README for the development commands. The application client itself needs a compatible API to operate on persistent records.

## Attribution

The record actor depends on the server and the authenticated identity. A label in a request is not proof of authorship. Do not treat a display label, including the demo actor namespace, as permission. These tests check what the client sends to a stand-in, not server-side isolation in a live workspace.
