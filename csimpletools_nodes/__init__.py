"""Node registry for ComfyUI-CSimpleTools.

Aggregates all node classes into ``NODE_CLASS_MAPPINGS`` (id -> class) and
``NODE_DISPLAY_NAME_MAPPINGS`` (id -> human-readable name) so that the package
root can expose a single set of tables to ComfyUI.

Nodes are grouped by category:

* ``csimpletools/workflow`` — workflow/utility nodes (see :mod:`csimpletools_nodes.workflow_nodes`)
"""

from csimpletools_nodes.workflow_nodes import CSimpleDirectoryClean, CSimpleDirectoryImageCount

NODE_CLASS_MAPPINGS = {
    "CSimpleDirectoryImageCount": CSimpleDirectoryImageCount,
    "CSimpleDirectoryClean": CSimpleDirectoryClean,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "CSimpleDirectoryImageCount": "CSimple Directory Image Count",
    "CSimpleDirectoryClean": "CSimple Directory Clean",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
