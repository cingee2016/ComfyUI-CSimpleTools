"""Image processing nodes for ComfyUI-CSimpleTools.

Category: ``csimpletools/image``

These nodes are scaffolding stubs: they expose a fully-formed ComfyUI node
contract (``INPUT_TYPES`` / ``RETURN_TYPES`` / ``FUNCTION`` / ``CATEGORY``) but
implement only pass-through logic for now. The private ``_*`` helpers are kept
as single-responsibility seams so real implementations (torch / numpy) can be
dropped in without touching the public node methods, and so the seams can be
unit-tested in isolation.
"""

from __future__ import annotations

# ComfyUI image tensors are torch tensors of shape ``[B, H, W, C]`` with values
# in ``[0, 1]``. We accept them by name and stay stringly-typed here so this
# module imports cleanly without a real ComfyUI runtime — essential for the
# offline test suite.
IMAGE = "IMAGE"


class CSimpleImageListSize:
    """Return the number of images in an image list.

    In ComfyUI an "image list" is a single batched tensor of shape
    ``[B, H, W, C]`` — the batch dimension ``B`` is the list size. This node
    reports that count as an ``INT``.
    """

    CATEGORY = "csimpletools/image"
    RETURN_TYPES = ("INT",)
    RETURN_NAMES = ("size",)
    FUNCTION = "size"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": (IMAGE,),
            },
        }

    def _list_size(self, images):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the batch/list size of an image tensor.

        Reads the first dimension (``B``). Returns ``0`` for a non-tensor or
        empty input so the node never crashes a running workflow.
        """
        try:
            return int(images.shape[0])
        except (AttributeError, IndexError, TypeError):
            return 0

    def size(self, images):  # noqa: ANN001, ANN202
        return (self._list_size(images),)
