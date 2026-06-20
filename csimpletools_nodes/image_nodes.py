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

import os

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


class CSimpleImageListSave:
    """Save every image in an image list to a directory.

    Accepts an image list (like :class:`CSimpleImageListSize`, so
    ``INPUT_IS_LIST`` is set to receive the whole list in one call), a target
    ``directory``, a ``filename_prefix``, and a ``clean_before_save`` switch.
    Each image is written as ``{prefix}_{index:04d}.png`` (index starts at 1),
    creating the directory if it doesn't exist. Returns the number of images
    saved as ``count``.

    When ``clean_before_save`` is enabled, every existing file directly inside
    ``directory`` is deleted before saving (non-recursively; subdirectories are
    preserved). This avoids stale files from a previous, larger run lingering
    after a smaller run.

    Being a side-effect node it sets ``OUTPUT_NODE = True`` (so it always stays
    in the execution graph) and ``IS_CHANGED`` returns ``NaN`` (so it is never
    satisfied by the output cache — every run re-saves, matching ComfyUI's own
    SaveImage behaviour).
    """

    CATEGORY = "csimpletools/image"
    RETURN_TYPES = ("INT",)
    RETURN_NAMES = ("count",)
    FUNCTION = "save"
    INPUT_IS_LIST = True
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": (IMAGE,),
                "directory": ("STRING", {"default": "", "multiline": False}),
                "filename_prefix": ("STRING", {"default": "image", "multiline": False}),
                "clean_before_save": ("BOOLEAN", {"default": False}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, images, directory, filename_prefix, clean_before_save):  # noqa: ANN001, ANN206
        # always re-execute (re-save) regardless of cached outputs
        return float("NaN")

    def _normalise_images(self, images):
        """Return a flat list of single-image tensors ``[1,H,W,C]``.

        With ``INPUT_IS_LIST`` set, ``images`` arrives as a Python list where
        each item may itself be a batched tensor ``[B,H,W,C]``. We split each
        batch into its individual images so every frame is saved separately.
        Non-tensor items are skipped.
        """
        try:
            import torch  # local import keeps the module import-side-effect free
        except ImportError:
            torch = None  # type: ignore[assignment]

        frames = []
        if not isinstance(images, (list, tuple)):
            images = [images]
        for item in images:
            if torch is not None and isinstance(item, torch.Tensor):
                if item.ndim == 4 and item.shape[0] > 0:
                    for i in range(item.shape[0]):
                        frames.append(item[i])
                elif item.ndim == 3:
                    frames.append(item)
        return frames

    def _tensor_to_pil(self, tensor):  # noqa: ANN001, ANN202 - pure seam
        """Convert a single ``[H,W,C]`` float tensor (range [0,1]) to a PIL image."""
        import numpy as np
        from PIL import Image as PILImage

        arr = tensor.detach().cpu().float().clamp(0, 1).numpy()
        arr = (arr * 255.0).round().astype(np.uint8)
        # PIL expects [H, W, C]
        channels = arr.shape[-1] if arr.ndim == 3 else 1
        if channels == 1:
            arr = arr.squeeze(-1)
            return PILImage.fromarray(arr, mode="L")
        return PILImage.fromarray(arr, mode="RGB")

    def _clean_files(self, directory):  # noqa: ANN001, ANN202 - pure seam
        """Delete every regular file directly inside ``directory``.

        Non-recursive (subdirectories are preserved). No-op for a missing or
        non-directory path; skips individual files that can't be removed.
        Mirrors CSimpleDirectoryClean._clean_files.
        """
        if not directory or not os.path.isdir(directory):
            return
        for entry in os.scandir(directory):
            if entry.is_file():
                try:
                    os.remove(entry.path)
                except OSError:
                    pass

    def _unwrap(self, value):  # noqa: ANN001, ANN202 - pure seam
        """Return a scalar input as-is, unwrapping a 1-element list/tuple.

        ``INPUT_IS_LIST`` makes ComfyUI pass EVERY input as a list, not just
        ``images``. So ``directory`` / ``filename_prefix`` / ``clean_before_save``
        arrive as e.g. ``["/path"]`` and must be unwrapped to the scalar before
        use. A value that is already a scalar (or a multi-element list) is
        handled: scalars pass through; multi-element lists take the first item.
        """
        if isinstance(value, (list, tuple)):
            return value[0] if len(value) > 0 else ""
        return value

    def _save(self, images, directory, filename_prefix, clean_before_save):  # noqa: ANN001, ANN202
        """Save images to ``directory`` and return the count written.

        ``images`` is kept as a list (the whole point of ``INPUT_IS_LIST``); the
        scalar inputs are unwrapped from their list wrapping first. Creates
        ``directory`` if missing. When ``clean_before_save`` is truthy, clears
        existing files in it first (non-recursively). Returns ``0`` (never
        raises) when the directory is empty, the image list is empty, or PIL is
        unavailable.
        """
        directory = self._unwrap(directory)
        filename_prefix = self._unwrap(filename_prefix)
        clean_before_save = self._unwrap(clean_before_save)
        if not directory:
            return 0
        os.makedirs(directory, exist_ok=True)
        if clean_before_save:
            self._clean_files(directory)
        frames = self._normalise_images(images)
        saved = 0
        try:
            from PIL import Image as PILImage  # noqa: F401  (guards availability)
        except ImportError:
            return 0

        for idx, tensor in enumerate(frames, start=1):
            pil = self._tensor_to_pil(tensor)
            filename = f"{filename_prefix}_{idx:04d}.png"
            pil.save(os.path.join(directory, filename))
            saved += 1
        return saved

    def save(self, images, directory, filename_prefix, clean_before_save):  # noqa: ANN001, ANN202
        return (self._save(images, directory, filename_prefix, clean_before_save),)
