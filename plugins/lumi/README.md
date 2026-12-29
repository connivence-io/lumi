# Lumi workspace plugin sources

This is a development tree, not an installer. The dashboard forwards supported requests to a separately configured core. Agent tools use the Python library copied under `vendor`. `desktop-src` connects the shared React workspace to a host SDK. Generated JavaScript is not distributed: run `npm run verify` inside this directory after installing the package dependencies as in the root README. A compatible host must supply React, its JSX runtime and the plugin SDK at runtime. The workspace skill has a separate MIT declaration. Do not use production data for tests.
