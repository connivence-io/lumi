"""The Python library of the Lumi plugin, used by both halves.

The backend (``dashboard/plugin_api.py``) and the agent half (``__init__.py`` of the
plugin) each import this package under their own root, so nothing here keeps state
that the two would have to share. ``docs/backend.md`` describes every module.
"""

PLUGIN_ID = "lumi"
PLUGIN_VERSION = "0.1.0"
