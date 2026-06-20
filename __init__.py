"""ComfyUI-CSimpleTools custom nodes package.

This is the entry point loaded by ComfyUI. It exposes the
``NODE_CLASS_MAPPINGS`` / ``NODE_DISPLAY_NAME_MAPPINGS`` tables and the
``WEB_DIRECTORY`` so that ComfyUI can register the nodes shipped by this plugin
and load the accompanying frontend extension.
"""

import os
import sys

# ComfyUI loads this file via importlib ``spec_from_file_location`` from an
# absolute path and does *not* add the plugin directory to ``sys.path``. The
# project itself has a top-level package named ``nodes`` — the same name as
# ComfyUI's own built-in ``nodes`` module — so a bare ``import nodes`` would
# resolve to ComfyUI's module, not ours. To stay importable both inside ComfyUI
# (loaded by path, CWD = ComfyUI root) and in the offline test suite (CWD =
# project root, where the project dir is already on ``sys.path``), we insert
# *this* plugin directory at the front of ``sys.path`` and then import our
# ``csimpletools_nodes`` package by an unambiguous name. We deliberately use a
# unique package directory name (``csimpletools_nodes``) so there is zero risk
# of ever shadowing ComfyUI's ``nodes``.
_PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
if _PLUGIN_DIR not in sys.path:
    sys.path.insert(0, _PLUGIN_DIR)

from csimpletools_nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS  # noqa: E402

# Tell ComfyUI where to find the frontend (JavaScript) extension, relative to
# the plugin root. Set to ``None`` once the JS side is dropped if it is unused.
WEB_DIRECTORY = "./web"

# Reset the variable registry at the start of every prompt so stored values
# don't leak between runs. add_on_prompt_handler fires once per submitted prompt
# (before validation/execution). IMPORTANT: the handler's return value REPLACES
# the prompt data (server.py trigger_on_prompt), so it MUST return the data
# unchanged — returning None here would null out the whole prompt and crash
# /prompt. If the API is unavailable we silently skip.
try:
    from server import PromptServer

    from csimpletools_nodes.variable_nodes import _VARIABLES

    def _clear_variables(data):  # noqa: ANN001, ANN202
        _VARIABLES.clear()
        return data  # MUST return the data, else the prompt is nulled out.

    PromptServer.instance.add_on_prompt_handler(_clear_variables)
except Exception:
    pass

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
