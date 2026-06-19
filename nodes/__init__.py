"""Node registry for ComfyUI-CSimpleTools.

Aggregates all node classes into ``NODE_CLASS_MAPPINGS`` (id -> class) and
``NODE_DISPLAY_NAME_MAPPINGS`` (id -> human-readable name) so that the package
root can expose a single set of tables to ComfyUI.

Nodes are grouped by category:

* ``csimpletools/image``   — image processing nodes (see :mod:`nodes.image_nodes`)
* ``csimpletools/workflow`` — workflow/utility nodes (see :mod:`nodes.workflow_nodes`)
"""

from nodes.workflow_nodes import CSimpleDirectoryImageCount

NODE_CLASS_MAPPINGS = {
    "CSimpleDirectoryImageCount": CSimpleDirectoryImageCount,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "CSimpleDirectoryImageCount": "CSimple Directory Image Count",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
