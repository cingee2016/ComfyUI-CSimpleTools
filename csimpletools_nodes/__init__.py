"""Node registry for ComfyUI-CSimpleTools.

Aggregates all node classes into ``NODE_CLASS_MAPPINGS`` (id -> class) and
``NODE_DISPLAY_NAME_MAPPINGS`` (id -> human-readable name) so that the package
root can expose a single set of tables to ComfyUI.

Nodes are grouped by category:

* ``csimpletools/workflow`` — workflow/utility nodes (see :mod:`csimpletools_nodes.workflow_nodes`)
"""

from csimpletools_nodes.image_nodes import (
    CSimpleImageListLoad,
    CSimpleImageListLoadOnce,
    CSimpleImageListPack,
    CSimpleImageListSave,
    CSimpleImageListSize,
    CSimpleImageListUnpack,
    CSimpleImageSave,
)
from csimpletools_nodes.workflow_nodes import (
    CSimpleAnyPassthrough,
    CSimpleAnyReroute,
    CSimpleAnyRerouteNamed,
    CSimpleDirectoryClean,
    CSimpleDirectoryImageCount,
    CSimpleDirectoryImageGroup,
    CSimpleFirstExistingDirectory,
    CSimpleFormattedString,
    CSimpleFormattedStringAB,
    CSimpleLoopStep,
    CSimpleShowTextList,
    CSimpleTimestamp,
)

NODE_CLASS_MAPPINGS = {
    "CSimpleImageListSize": CSimpleImageListSize,
    "CSimpleImageListSave": CSimpleImageListSave,
    "CSimpleImageListLoad": CSimpleImageListLoad,
    "CSimpleImageListLoadOnce": CSimpleImageListLoadOnce,
    "CSimpleImageListPack": CSimpleImageListPack,
    "CSimpleImageListUnpack": CSimpleImageListUnpack,
    "CSimpleImageSave": CSimpleImageSave,
    "CSimpleDirectoryImageCount": CSimpleDirectoryImageCount,
    "CSimpleDirectoryClean": CSimpleDirectoryClean,
    "CSimpleFirstExistingDirectory": CSimpleFirstExistingDirectory,
    "CSimpleAnyPassthrough": CSimpleAnyPassthrough,
    "CSimpleAnyReroute": CSimpleAnyReroute,
    "CSimpleAnyRerouteNamed": CSimpleAnyRerouteNamed,
    "CSimpleFormattedString": CSimpleFormattedString,
    "CSimpleFormattedStringAB": CSimpleFormattedStringAB,
    "CSimpleLoopStep": CSimpleLoopStep,
    "CSimpleTimestamp": CSimpleTimestamp,
    "CSimpleDirectoryImageGroup": CSimpleDirectoryImageGroup,
    "CSimpleShowTextList": CSimpleShowTextList,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "CSimpleImageListSize": "CSimple Image List Size",
    "CSimpleImageListSave": "CSimple Image List Save",
    "CSimpleImageListLoad": "CSimple Image List Load",
    "CSimpleImageListLoadOnce": "CSimple Image List Load Once",
    "CSimpleImageListPack": "CSimple Image List Pack",
    "CSimpleImageListUnpack": "CSimple Image List Unpack",
    "CSimpleImageSave": "CSimple Image Save",
    "CSimpleDirectoryImageCount": "CSimple Directory Image Count",
    "CSimpleDirectoryImageGroup": "CSimple Directory Image Group",
    "CSimpleDirectoryClean": "CSimple Directory Clean",
    "CSimpleFirstExistingDirectory": "CSimple First Existing Directory",
    "CSimpleAnyPassthrough": "CSimple Any Passthrough",
    "CSimpleAnyReroute": "CSimple Any Reroute",
    "CSimpleAnyRerouteNamed": "CSimple Any Reroute (Named)",
    "CSimpleFormattedString": "CSimple Formatted String",
    "CSimpleFormattedStringAB": "CSimple Formatted String (ab)",
    "CSimpleTimestamp": "CSimple Timestamp",
    "CSimpleLoopStep": "CSimple Loop Step",
    "CSimpleShowTextList": "CSimple Show Text List",
}

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
