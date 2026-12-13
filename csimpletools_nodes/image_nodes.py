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

import logging
import os

from csimpletools_nodes.utils import ImagePath

logger = logging.getLogger(__name__)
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
    """Pick one item out of an image list and emit its contents as a new image list.

    ``unpack`` is the 0-based index of the item to pick. The picked item is
    returned under ``OUTPUT_IS_LIST``, so its *elements* become the entries of
    the output list. Fed by :class:`CSimpleImageListPack` — whose items are
    themselves image lists — this selects the ``unpack``-th group. When
    ``unpack`` is negative or not below the list size nothing is picked and the
    output is an empty image list; the node never raises on a bad index.
    """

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

    def _relist(self, images, unpack):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return ``images[unpack]``, or ``[]`` when the index is out of range.

        In ComfyUI every input of this node arrives wrapped in a 1-element
        list (``INPUT_IS_LIST``), so the index is unwrapped from such a list
        first; a plain number is accepted too. Negative indices are rejected
        instead of being read as Python's wrap-around indexing.
        """
        index = unpack[0] if isinstance(unpack, (list, tuple)) else unpack
        if 0 <= index < len(images):
            return images[index]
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

    ``use_index`` (on by default) controls that ``_{index:04d}`` part.
    Switched off, files are written as ``{prefix}[_{suffix}].png``.

    ``overwrite`` (off by default) decides what happens when the file already
    exists. On: it is replaced — with ``use_index`` on the index still counts
    up within a run (from 1 on every run); with ``use_index`` off images that
    share a prefix/suffix within a run overwrite each other. Off: a free name
    is used instead — with ``use_index`` on the index is incremented, with
    ``use_index`` off a 4-digit ``_{index:04d}`` is appended to the end of the
    whole file name (``{prefix}[_{suffix}]_{index:04d}.png``).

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
                "directory": ("STRING", {"default": "", "multiline": True}),
                "filename_prefix": ("STRING", {"default": "image", "multiline": False}),
                "filename_suffix": ("STRING", {"default": "", "multiline": False}),
                "clean_before_save": ("BOOLEAN", {"default": False}),
                # 放在最后：ComfyUI 按 widget 顺序存取工作流里的值，插到中间会让旧工作流错位。
                "use_index": ("BOOLEAN", {"default": True}),
                "overwrite": ("BOOLEAN", {"default": False}),
            },
        }

    @classmethod
    def IS_CHANGED(  # noqa: ANN001, ANN206
        cls,
        images,
        directory,
        filename_prefix,
        filename_suffix,
        clean_before_save,
        use_index=True,
        overwrite=False,
    ):
        # always re-execute (re-save) regardless of cached outputs
        return float("NaN")

    def _normalise_images(self, images):
        """Return a flat list of single-image tensors ``[H,W,C]``.

        With ``INPUT_IS_LIST`` set, ``images`` arrives as a Python list where
        each item may itself be a batched tensor ``[B,H,W,C]``. Every batch is
        split into its individual images (:func:`_split_frames`) so each frame
        is saved separately. Non-tensor items are skipped.
        """
        if not isinstance(images, (list, tuple)):
            images = [images]
        frames = []
        for item in images:
            frames.extend(_split_frames(item))
        return frames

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

    def _name_part_for(self, name_part, item_index):
        """返回 ``images`` 第 ``item_index`` 项对应的文件名前缀或后缀。

        ``INPUT_IS_LIST`` 下，多个 STRING 输出接到 ``filename_prefix`` /
        ``filename_suffix`` 时它是一个列表，此时第 i 项图片使用列表里第 i 个
        字符串。只有一个元素或不是列表时，所有图片共用同一个值。列表比图片短时，
        多出的图片使用空字符串。
        """
        if not isinstance(name_part, (list, tuple)) or len(name_part) <= 1:
            return self._unwrap(name_part)
        return name_part[item_index] if item_index < len(name_part) else ""

    def _target_path(self, directory, prefix, suffix, use_index, overwrite, last_index):  # noqa: ANN001, ANN202
        """返回下一张图的保存路径 ``(path, index)``。

        ``overwrite`` 为真：直接用当前名字，文件已存在就覆盖。``use_index``
        开启时序号仍逐张递增；关闭时同名的图会互相覆盖，``index`` 原样返回。

        ``overwrite`` 为假：文件已存在就换一个不冲突的名字。``use_index``
        开启时递增 ``_{index:04d}``；关闭时先试不带序号的名字，冲突后才在
        整个文件名最后加 4 位序号（``{prefix}[_{suffix}]_{index:04d}.png``）。

        ``index`` 是本次调用内已用到的最大序号，初始为 0。
        """
        if overwrite:
            if not use_index:
                return os.path.join(directory, _build_unindexed_filename(prefix, suffix)), last_index
            index = last_index + 1
            return os.path.join(directory, _build_filename(prefix, index, suffix)), index
        if use_index:
            return _next_unique_path(directory, prefix, suffix, start_index=last_index + 1)
        # 不带序号：本次调用还没加过序号且名字没被占用时，直接用不带序号的名字
        stem = _build_stem(prefix, suffix)
        unindexed = os.path.join(directory, _build_unindexed_filename(prefix, suffix))
        if last_index == 0 and not os.path.exists(unindexed):
            return unindexed, last_index
        return _next_unique_path(directory, stem, "", start_index=last_index + 1)

    def _save(  # noqa: ANN001, ANN202
        self,
        images,
        directory,
        filename_prefix,
        filename_suffix,
        clean_before_save,
        use_index=True,
        overwrite=False,
    ):
        """Save images to ``directory`` and return the count written.

        ``images`` is kept as a list (the whole point of ``INPUT_IS_LIST``); the
        scalar inputs are unwrapped from their list wrapping first, except
        ``filename_prefix`` / ``filename_suffix`` which may carry one value per
        image (see :meth:`_name_part_for`). Creates
        ``directory`` if missing. When ``clean_before_save`` is truthy, clears
        existing files in it first (non-recursively). Returns ``0`` (never
        raises) when the directory is empty, the image list is empty, or PIL is
        unavailable.

        Naming and existing-file handling (``use_index`` / ``overwrite``) live
        in :meth:`_target_path`.
        """
        directory = self._unwrap(directory)
        clean_before_save = self._unwrap(clean_before_save)
        use_index = self._unwrap(use_index)
        overwrite = self._unwrap(overwrite)
        if not directory:
            return 0
        os.makedirs(directory, exist_ok=True)
        if clean_before_save:
            self._clean_files(directory)
        saved = 0
        try:
            from PIL import Image as PILImage  # noqa: F401  (guards availability)
        except ImportError:
            return 0

        items = images if isinstance(images, (list, tuple)) else [images]
        idx = 0
        for item_index, item in enumerate(items):
            prefix = self._name_part_for(filename_prefix, item_index)
            suffix = self._name_part_for(filename_suffix, item_index)
            for tensor in self._normalise_images(item):
                filepath, idx = self._target_path(directory, prefix, suffix, use_index, overwrite, idx)
                _tensor_to_pil(tensor).save(filepath)
                saved += 1
        logger.info(f"Saved {saved} images to {directory}")
        return saved

    def save(  # noqa: ANN001, ANN202
        self,
        images,
        directory,
        filename_prefix,
        filename_suffix,
        clean_before_save,
        use_index=True,
        overwrite=False,
    ):
        return (
            self._save(images, directory, filename_prefix, filename_suffix, clean_before_save, use_index, overwrite),
        )


def _build_filename(prefix, index, suffix, extension="png", index_width=4):
    """Build a save filename from parts.

    Yields ``{prefix}_{index:0Nd}_{suffix}.{ext}``; when ``suffix`` is empty the
    trailing ``_`` is dropped, giving ``{prefix}_{index:0Nd}.{ext}``. Shared by
    both save nodes so the naming stays consistent.
    """
    core = f"{prefix}_{index:0{index_width}d}"
    if suffix:
        core = f"{core}_{suffix}"
    return f"{core}.{extension}"


def _build_stem(prefix, suffix):
    """Return ``{prefix}[_{suffix}]`` — the name without any index or extension."""
    return f"{prefix}_{suffix}" if suffix else prefix


def _build_unindexed_filename(prefix, suffix, extension="png"):
    """Build ``{prefix}[_{suffix}].png`` — no index.

    Used by :class:`CSimpleImageListSave` when ``use_index`` is off; an empty
    ``suffix`` leaves no trailing ``_``.
    """
    return f"{_build_stem(prefix, suffix)}.{extension}"


def _split_frames(tensor):  # noqa: ANN001, ANN202 - pure seam
    """Split one image tensor into a list of single-image ``[H,W,C]`` tensors.

    A batched ``[B,H,W,C]`` tensor yields one frame per batch entry; a single
    ``[H,W,C]`` tensor is returned as a one-element list. Non-tensor input, an
    empty batch, or any other shape yields ``[]``. Shared by both save nodes.
    """
    try:
        import torch  # local import keeps the module import-side-effect free
    except ImportError:
        return []

    if not isinstance(tensor, torch.Tensor):
        return []
    if tensor.ndim == 4 and tensor.shape[0] > 0:
        return [tensor[i] for i in range(tensor.shape[0])]
    if tensor.ndim == 3:
        return [tensor]
    return []


def _tensor_to_pil(tensor):  # noqa: ANN001, ANN202 - pure seam
    """Convert a single ``[H,W,C]`` float tensor (range [0,1]) to a PIL image."""
    import numpy as np
    from PIL import Image as PILImage

    arr = tensor.detach().cpu().float().clamp(0, 1).numpy()
    arr = (arr * 255.0).round().astype(np.uint8)
    # PIL expects [H, W, C]
    if arr.ndim == 3 and arr.shape[-1] == 1:
        arr = arr.squeeze(-1)
    # 不指定 mode，由 Pillow 按通道数推断（L / RGB / RGBA）；
    # 写死 RGB 会把 4 通道图按字节错位解码。
    return PILImage.fromarray(arr)


def _next_unique_path(directory, prefix, suffix, start_index=1):  # noqa: ANN001, ANN202 - pure seam
    """Return the first ``{prefix}_{index:04d}[_{suffix}].png`` path in
    ``directory`` that does not already exist, scanning from ``start_index``
    upward.

    Returns ``(path, index)``. Existing files are never overwritten; a free
    name below the highest existing index is reused (the scan starts at
    ``start_index``, not after the last file). Shared by both save nodes so
    the naming stays consistent.
    """
    index = start_index
    while True:
        candidate = os.path.join(directory, _build_filename(prefix, index, suffix))
        if not os.path.exists(candidate):
            return candidate, index
        index += 1


class CSimpleImageListLoadOnce:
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

    This node defines no ``IS_CHANGED``, so ComfyUI caches its output by its
    inputs: re-running with the same ``directory`` / ``include_subdirectories``
    / ``start`` / ``batch`` reuses the previously loaded list instead of
    re-scanning the directory. Use :class:`CSimpleImageListLoad` to pick up
    files added or removed since the last run.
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
                "start": ("INT", {"default": 0}),
                "batch": ("INT", {"default": -1, "min": -99}),
            },
        }

    # @classmethod
    # def IS_CHANGED(cls, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN206
    #     # the directory contents may change between runs even if the path string
    #     # is unchanged — force a fresh scan every run.
    #     return float("NaN")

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

    def _load(self, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN202 - pure seam
        """Return a list of image tensors for the given directory.

        Unreadable/corrupt files are skipped (they don't abort the load). The
        list is empty for a missing/empty directory.
        """
        if batch <= 0:
            paths = ImagePath.collect_paths(directory, include_subdirectories)
        else:
            paths = ImagePath.collect_paths(directory, include_subdirectories)[start : start + batch]
        tensors = []
        for path in paths:
            tensor = self._load_image(path)
            # logger.info(f"Loaded image {path} as {tensor.shape}")
            if tensor is not None:
                tensors.append(tensor)
        logger.info(f"Loaded {len(tensors)} images from {directory}")
        return tensors

    def load(self, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN202
        # Returning a 1-tuple whose single element is the list, combined with
        # OUTPUT_IS_LIST=(True,), makes ComfyUI unroll it into an image list.
        return (self._load(directory, include_subdirectories, start, batch),)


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
                "start": ("INT", {"default": 0}),
                "batch": ("INT", {"default": -1, "min": -99}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN206
        # the directory contents may change between runs even if the path string
        # is unchanged — force a fresh scan every run.
        return float("NaN")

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

    def _load(self, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN202 - pure seam
        """Return a list of image tensors for the given directory.

        Unreadable/corrupt files are skipped (they don't abort the load). The
        list is empty for a missing/empty directory.
        """
        if batch <= 0:
            paths = ImagePath.collect_paths(directory, include_subdirectories)
        else:
            paths = ImagePath.collect_paths(directory, include_subdirectories)[start : start + batch]
        tensors = []
        for path in paths:
            tensor = self._load_image(path)
            # logger.info(f"Loaded image {path} as {tensor.shape}")
            if tensor is not None:
                tensors.append(tensor)
        logger.info(f"Loaded {len(tensors)} images from {directory}")
        return tensors

    def load(self, directory, include_subdirectories, start, batch):  # noqa: ANN001, ANN202
        # Returning a 1-tuple whose single element is the list, combined with
        # OUTPUT_IS_LIST=(True,), makes ComfyUI unroll it into an image list.
        return (self._load(directory, include_subdirectories, start, batch),)


class CSimpleImageSave:
    """Save a single image (or batch) and pass it through unchanged.

    Inputs:
    * ``image``           — an IMAGE, possibly batched ``[B, H, W, C]``. Each
      frame in the batch is written separately.
    * ``directory``       — target directory (created if missing).
    * ``filename_prefix`` — file-name prefix (default ``"image"``).
    * ``filename_suffix`` — file-name suffix (default ``""``).

    Files are written as ``{prefix}_{index:04d}_{suffix}.png``; when ``suffix``
    is empty the trailing ``_`` is dropped, giving ``{prefix}_{index:04d}.png``.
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
            frames = _split_frames(image)
            try:
                from PIL import Image as PILImage  # noqa: F401  (guards availability)
            except ImportError:
                return image
            for frame in frames:
                pil = _tensor_to_pil(frame)
                path, _index = _next_unique_path(directory, filename_prefix, filename_suffix)
                try:
                    pil.save(path)
                    logger.info(f"Saved image to {path}")
                except OSError:
                    # if a single save fails, keep going so other frames can still save
                    pass
        return image

    def save(self, image, directory, filename_prefix, filename_suffix):  # noqa: ANN001, ANN202
        return (self._save(image, directory, filename_prefix, filename_suffix),)
