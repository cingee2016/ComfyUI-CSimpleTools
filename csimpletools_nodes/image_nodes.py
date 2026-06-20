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

    In ComfyUI, wiring several image outputs into one ``IMAGE`` input produces
    an *image list*. By default ComfyUI iterates over the list and calls the
    node once per item — which would report ``1`` five times instead of ``5``.
    Setting ``INPUT_IS_LIST = True`` makes ComfyUI pass the whole list into a
    single ``size()`` call, so we can count all items: that count is the size.
    """

    CATEGORY = "csimpletools/image"
    RETURN_TYPES = ("INT",)
    RETURN_NAMES = ("size",)
    FUNCTION = "size"
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": (IMAGE,),
            },
        }

    def _list_size(self, images):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the number of items in an image list.

        With ``INPUT_IS_LIST`` set, ``images`` arrives as a Python list/tuple
        of image tensors (one per connected image); its ``len`` is the size.
        We also tolerate a plain tensor (fall back to its batch dim ``B``) so
        the node stays useful if ComfyUI ever hands a batched tensor directly,
        and to ``0`` for missing/empty/non-tensor input so a workflow never
        crashes on bad input.
        """
        # Case 1: a Python list/tuple of images (the INPUT_IS_LIST shape).
        if isinstance(images, (list, tuple)):
            return len(images)
        # Case 2: a single batched tensor [B, H, W, C] — fall back to B.
        try:
            return int(images.shape[0])
        except (AttributeError, IndexError, TypeError):
            return 0

    def size(self, images):  # noqa: ANN001, ANN202
        return (self._list_size(images),)
