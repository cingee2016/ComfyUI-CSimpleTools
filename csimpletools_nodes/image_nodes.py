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


class CSimpleImageListPackSize:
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
                "pack": ("INT", {"default": 5}),
            },
        }

    def _list_size(self, images, pack):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the number of items in an image list.

        With ``INPUT_IS_LIST`` set, ``images`` arrives as a Python list/tuple
        of image tensors (one per connected image); its ``len`` is the size.
        We also tolerate a plain tensor (fall back to its batch dim ``B``) so
        the node stays useful if ComfyUI ever hands a batched tensor directly,
        and to ``0`` for missing/empty/non-tensor input so a workflow never
        crashes on bad input.
        """
        # Case 1: a Python list/tuple of images (the INPUT_IS_LIST shape).
        print(pack)
        if isinstance(images, (list, tuple)):
            if isinstance(pack, int):
                return len(images) / pack + 1
            else:
                return len(images) / pack[0] + 1
        # Case 2: a single batched tensor [B, H, W, C] — fall back to B.
        try:
            if isinstance(pack, int):
                return int(images.shape[0]) / pack + 1
            else:
                return int(images.shape[0]) / pack[0] + 1
        except (AttributeError, IndexError, TypeError):
            return 0

    def size(self, images, pack):  # noqa: ANN001, ANN202
        return (self._list_size(images, pack),)

class CSimpleImageListPack:
    CATEGORY = "csimpletools/image"
    RETURN_TYPES = (IMAGE, "INT")
    RETURN_NAMES = ("images", "count")
    OUTPUT_IS_LIST = (True, False)
    FUNCTION = "relist"
    INPUT_IS_LIST = (True, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": (IMAGE,),
                "pack": ("INT", {"default": 5}),
            },
        }

    def group_by_n(self, lst, n):
        # 步长n截取，最后不足n个自成一组
        if isinstance(n, int):
            return [lst[i : i + n] for i in range(0, len(lst), n)]
        if isinstance(n, list):
            return [lst[i : i + n[0]] for i in range(0, len(lst), n[0])]
        return [lst[i : i + 5] for i in range(0, len(lst), 5)]

    def _relist(self, images, pack):  # noqa: ANN001, ANN202 - pure seam for testing
        return self.group_by_n(images, pack)

    def relist(self, images, pack):  # noqa: ANN001, ANN202
        lst = self._relist(images, pack)
        return (lst, len(lst))


class CSimpleImageListUnpack:
    CATEGORY = "csimpletools/image"
    RETURN_TYPES = (IMAGE,)
    RETURN_NAMES = ("images",)
    OUTPUT_IS_LIST = (True,)
    FUNCTION = "relist"
    INPUT_IS_LIST = (True, False)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": (IMAGE,),
                "unpack": ("INT", {"default": 0}),
            },
        }

    def _relist(self, images, unpack):
        size = len(images)
        if unpack[0] < size:  # noqa: ANN001, ANN202 - pure seam for testing
            return images[unpack[0]]  # noqa: ANN001, ANN202 - pure seam for testing
        return []

    def relist(self, images, unpack):  # noqa: ANN001, ANN202
        return (self._relist(images, unpack),)


class CSimpleImageListSave:
    """Save every image in an image list to a directory.

    Accepts an image list (like :class:`CSimpleImageListSize`, so
    ``INPUT_IS_LIST`` is set to receive the whole list in one call), a target
    ``directory``, a ``filename_prefix``, a ``filename_suffix``, and a
    ``clean_before_save`` switch. Each image is written as
    ``{prefix}_{index:04d}[_{suffix}].png`` (index starts at 1; the trailing
    ``_`` is dropped when ``suffix`` is empty), creating the directory if it
    doesn't exist. Returns the number of images saved as ``count``.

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
                "filename_suffix": ("STRING", {"default": "", "multiline": False}),
                "clean_before_save": ("BOOLEAN", {"default": False}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, images, directory, filename_prefix, filename_suffix, clean_before_save):  # noqa: ANN001, ANN206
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

    def _save(self, images, directory, filename_prefix, filename_suffix, clean_before_save):  # noqa: ANN001, ANN202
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
        filename_suffix = self._unwrap(filename_suffix)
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
            filename = _build_filename(filename_prefix, idx, filename_suffix, index_width=4)
            pil.save(os.path.join(directory, filename))
            saved += 1
        return saved

    def save(self, images, directory, filename_prefix, filename_suffix, clean_before_save):  # noqa: ANN001, ANN202
        return (self._save(images, directory, filename_prefix, filename_suffix, clean_before_save),)


# Image file extensions loaded by :class:`CSimpleImageListLoad`.
# Kept lowercased and as a tuple for endswith() checks.
LOADABLE_IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")


def _build_filename(prefix, index, suffix, extension="png", index_width=5):
    """Build a save filename from parts.

    Yields ``{prefix}_{index:0Nd}_{suffix}.{ext}``; when ``suffix`` is empty the
    trailing ``_`` is dropped, giving ``{prefix}_{index:0Nd}.{ext}``. Shared by
    both save nodes so the naming stays consistent.
    """
    core = f"{prefix}_{index:0{index_width}d}"
    if suffix:
        core = f"{core}_{suffix}"
    return f"{core}.{extension}"


def _unwrap(value):
    """Return a scalar input as-is, unwrapping a 1-element list/tuple.

    ``INPUT_IS_LIST`` makes ComfyUI pass EVERY input as a list; scalar inputs
    (directory/prefix/suffix/clean flag) must be unwrapped before use.
    """
    if isinstance(value, (list, tuple)):
        return value[0] if len(value) > 0 else ""
    return value


class CSimpleImageListLoad:
    """Load every image in a directory and return it as an image list.

    Inputs:
    * ``directory``           — path to scan.
    * ``include_subdirectories`` — when ``False`` (default) only images directly
      inside ``directory`` are loaded, in case-insensitive alphabetical order by
      filename. When ``True`` the whole subtree is walked in depth-first
      pre-order: directories are visited in alphabetical order, and within each
      directory the files are emitted alphabetically before descending.

    Output is an image list (via ``OUTPUT_IS_LIST``), so downstream list-aware
    nodes (e.g. :class:`CSimpleImageListSize`, :class:`CSimpleImageListSave`)
    see one entry per image.

    ``IS_CHANGED`` returns ``NaN`` so the directory contents are re-scanned on
    every run (the filesystem may change between runs even if the path string
    is unchanged).
    """

    CATEGORY = "csimpletools/image"
    RETURN_TYPES = (IMAGE,)
    RETURN_NAMES = ("images",)
    FUNCTION = "load"
    OUTPUT_IS_LIST = (True,)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"default": "", "multiline": True}),
                "include_subdirectories": ("BOOLEAN", {"default": False}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, directory, include_subdirectories):  # noqa: ANN001, ANN206
        # the directory contents may change between runs even if the path string
        # is unchanged — force a fresh scan every run.
        return float("NaN")

    def _is_image(self, name):  # noqa: ANN001, ANN202 - pure seam
        """True iff ``name`` has a loadable image extension (case-insensitive)."""
        return name.lower().endswith(LOADABLE_IMAGE_EXTENSIONS)

    def _list_files_flat(self, directory):  # noqa: ANN001, ANN202 - pure seam
        """Return image paths directly inside ``directory``, alphabetical order."""
        if not directory or not os.path.isdir(directory):
            return []
        names = [e.name for e in os.scandir(directory) if e.is_file() and self._is_image(e.name)]
        names.sort(key=str.lower)
        return [os.path.join(directory, n) for n in names]

    def _list_files_dfs(self, directory):  # noqa: ANN001, ANN202 - pure seam
        """Return image paths under ``directory`` in depth-first pre-order.

        Within each directory, files are emitted alphabetically (by name,
        case-insensitive) BEFORE descending into subdirectories — and the
        subdirectories themselves are visited alphabetically. This gives a
        stable, intuitive DFS order.
        """
        if not directory or not os.path.isdir(directory):
            return []
        results = []

        def visit(path):
            entries = list(os.scandir(path))
            files = sorted(
                (e for e in entries if e.is_file() and self._is_image(e.name)),
                key=lambda e: e.name.lower(),
            )
            subdirs = sorted((e for e in entries if e.is_dir()), key=lambda e: e.name.lower())
            # emit this directory's files first, then recurse into each subdir in order
            for f in files:
                results.append(f.path)
            for d in subdirs:
                visit(d.path)

        visit(directory)
        return results

    def _collect_paths(self, directory, include_subdirectories):  # noqa: ANN001, ANN202
        if include_subdirectories:
            return self._list_files_dfs(directory)
        return self._list_files_flat(directory)

    def _load_image(self, path):  # noqa: ANN001, ANN202 - pure seam
        """Decode an image file into a ComfyUI-style ``[H,W,C]`` float tensor.

        Returns ``None`` if the file can't be decoded (so a single bad file
        doesn't abort the whole load). Uses PIL + numpy + torch.
        """
        try:
            import numpy as np
            import torch
            from PIL import Image as PILImage
        except ImportError:
            return None

        try:
            with PILImage.open(path) as img:
                img = img.convert("RGB")
                arr = np.array(img).astype(np.float32) / 255.0  # [H, W, C]
            # 核心修复：使用 .unsqueeze(0) 增加 Batch 维度 -> [1, H, W, C]
            return torch.from_numpy(arr).unsqueeze(0)
        except (OSError, ValueError):
            return None

    def _load(self, directory, include_subdirectories):  # noqa: ANN001, ANN202 - pure seam
        """Return a list of image tensors for the given directory.

        Unreadable/corrupt files are skipped (they don't abort the load). The
        list is empty for a missing/empty directory.
        """
        paths = self._collect_paths(directory, include_subdirectories)
        tensors = []
        for path in paths:
            tensor = self._load_image(path)
            if tensor is not None:
                tensors.append(tensor)
        return tensors

    def load(self, directory, include_subdirectories):  # noqa: ANN001, ANN202
        # Returning a 1-tuple whose single element is the list, combined with
        # OUTPUT_IS_LIST=(True,), makes ComfyUI unroll it into an image list.
        return (self._load(directory, include_subdirectories),)


class CSimpleImageSave:
    """Save a single image (or batch) and pass it through unchanged.

    Inputs:
    * ``image``           — an IMAGE, possibly batched ``[B, H, W, C]``. Each
      frame in the batch is written separately.
    * ``directory``       — target directory (created if missing).
    * ``filename_prefix`` — file-name prefix (default ``"image"``).
    * ``filename_suffix`` — file-name suffix (default ``""``).

    Files are written as ``{prefix}_{index:05d}_{suffix}.png``; when ``suffix``
    is empty the trailing ``_`` is dropped, giving ``{prefix}_{index:05d}.png``.
    The index starts at 1 and is incremented until a name is found that does NOT
    already exist in the directory — so existing files are never overwritten.
    Each frame in a batch gets its own unique index. The image is returned
    unchanged (passthrough) so the node can sit inline in a pipeline.

    Side-effect node: ``OUTPUT_NODE = True`` (always in the graph) and
    ``IS_CHANGED`` returns ``NaN`` (re-saves every run; existing files are
    preserved by the conflict-incrementing index).
    """

    CATEGORY = "csimpletools/image"
    RETURN_TYPES = (IMAGE,)
    RETURN_NAMES = ("image",)
    FUNCTION = "save"
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "image": (IMAGE,),
                "directory": ("STRING", {"default": "", "multiline": False}),
                "filename_prefix": ("STRING", {"default": "image", "multiline": False}),
                "filename_suffix": ("STRING", {"default": "", "multiline": False}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, image, directory, filename_prefix, filename_suffix):  # noqa: ANN001, ANN206
        return float("NaN")

    def _tensor_to_pil(self, tensor):  # noqa: ANN001, ANN202 - pure seam
        """Convert a single ``[H,W,C]`` float tensor (range [0,1]) to a PIL image."""
        import numpy as np
        from PIL import Image as PILImage

        arr = tensor.detach().cpu().float().clamp(0, 1).numpy()
        arr = (arr * 255.0).round().astype(np.uint8)
        if arr.ndim == 3 and arr.shape[-1] == 1:
            arr = arr.squeeze(-1)
            return PILImage.fromarray(arr, mode="L")
        return PILImage.fromarray(arr, mode="RGB")

    def _normalise_frames(self, image):  # noqa: ANN001, ANN202 - pure seam
        """Split a ``[B,H,W,C]`` batch (or single ``[H,W,C]``) into a list of
        single-image tensors. Non-tensor input yields an empty list."""
        try:
            import torch
        except ImportError:
            return []

        if not isinstance(image, torch.Tensor):
            return []
        if image.ndim == 4 and image.shape[0] > 0:
            return [image[i] for i in range(image.shape[0])]
        if image.ndim == 3:
            return [image]
        return []

    def _next_unique_path(self, directory, prefix, suffix, start_index=1):  # noqa: ANN001, ANN202
        """Return the first ``{prefix}_{index:05d}[_{suffix}].png`` path in
        ``directory`` that does not already exist, scanning from ``start_index``
        upward.

        Index width is fixed at 5 (ComfyUI SaveImage convention). Gaps are not
        filled — we only ever append, never overwrite.
        """
        index = start_index
        while True:
            candidate = os.path.join(directory, _build_filename(prefix, index, suffix))
            if not os.path.exists(candidate):
                return candidate, index
            index += 1

    def _save(self, image, directory, filename_prefix, filename_suffix):  # noqa: ANN001, ANN202
        """Save each frame to ``directory`` with a non-colliding index.

        Returns the image unchanged. Creates the directory if missing. No-op
        (still returns the image) when the directory is empty or PIL is
        unavailable — a save failure must not break the passthrough contract.
        """
        if directory:
            try:
                os.makedirs(directory, exist_ok=True)
            except OSError:
                return image
            frames = self._normalise_frames(image)
            try:
                from PIL import Image as PILImage  # noqa: F401  (guards availability)
            except ImportError:
                return image
            for frame in frames:
                pil = self._tensor_to_pil(frame)
                path, _index = self._next_unique_path(directory, filename_prefix, filename_suffix)
                try:
                    pil.save(path)
                except OSError:
                    # if a single save fails, keep going so other frames can still save
                    pass
        return image

    def save(self, image, directory, filename_prefix, filename_suffix):  # noqa: ANN001, ANN202
        return (self._save(image, directory, filename_prefix, filename_suffix),)
