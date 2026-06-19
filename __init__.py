"""ComfyUI-CSimpleTools custom nodes package.

This is the entry point loaded by ComfyUI. It exposes the
``NODE_CLASS_MAPPINGS`` / ``NODE_DISPLAY_NAME_MAPPINGS`` tables and the
``WEB_DIRECTORY`` so that ComfyUI can register the nodes shipped by this plugin
and load the accompanying frontend extension.
"""

from nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

# Tell ComfyUI where to find the frontend (JavaScript) extension, relative to
# the plugin root. Set to ``None`` once the JS side is dropped if it is unused.
WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
