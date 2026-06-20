"""Workflow / utility nodes for ComfyUI-CSimpleTools.

Category: ``csimpletools/workflow``

Like the image nodes, these are scaffolding stubs. They wire up the full node
contract and use generic (``*`` / ``*`` ) types where the real behaviour is not
yet implemented, so they can be exercised by the offline test suite without a
running ComfyUI.
"""

from __future__ import annotations

import os

# Wildcard type accepted by ComfyUI — matches anything. Used for the generic
# routing / pass-through nodes below.
ANY = "*"


# Image file extensions counted by :class:`CSimpleDirectoryImageCount`.
# Kept lowercased and as a set for O(1) suffix lookups.
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


class CSimpleDirectoryImageCount:
    """Count image files in a directory.

    Scans ``directory`` (non-recursively) and returns how many files match the
    accepted image extensions ``['.jpg', '.jpeg', '.png', '.webp']`` (case
    insensitive). Returns ``0`` for an empty directory or a path that is not a
    directory; this keeps workflows robust to missing/placeholder paths.

    Outputs:
    * ``directory`` — the input directory path, echoed back so downstream
      nodes can consume it.
    * ``count``    — number of matching image files.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING", "INT")
    RETURN_NAMES = ("directory", "count")
    FUNCTION = "count"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"default": "", "multiline": False}),
            },
        }

    def _count_images(self, directory):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the number of image files directly inside ``directory``.

        Returns ``0`` if the path does not exist or is not a directory so the
        node never crashes a running workflow on a bad path.
        """
        if not directory or not os.path.isdir(directory):
            return 0
        count = 0
        for entry in os.scandir(directory):
            if entry.is_file() and os.path.splitext(entry.name)[1].lower() in IMAGE_EXTENSIONS:
                count += 1
        return count

    def count(self, directory):  # noqa: ANN001, ANN202
        return (directory, self._count_images(directory))


class CSimpleDirectoryClean:
    """Clear the files in a directory.

    Deletes every regular file directly inside ``directory`` (non-recursively —
    subdirectories and their contents are left untouched). The directory path is
    echoed back as the output so downstream nodes can consume it.

    Robustness: if ``directory`` does not exist or is not a directory, nothing
    is deleted and the path is returned unchanged — the node never raises, so a
    bad path can't crash a running workflow.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("directory",)
    FUNCTION = "clean"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"default": "", "multiline": False}),
            },
        }

    def _clean_files(self, directory):  # noqa: ANN001, ANN202 - pure seam for testing
        """Delete every regular file directly inside ``directory``.

        Returns the number of files removed. Subdirectories are skipped. No-op
        (returns ``0``) when the path is missing or not a directory.
        """
        if not directory or not os.path.isdir(directory):
            return 0
        removed = 0
        for entry in os.scandir(directory):
            if entry.is_file():
                try:
                    os.remove(entry.path)
                    removed += 1
                except OSError:
                    # skip files that can't be removed (permissions, etc.)
                    pass
        return removed

    def clean(self, directory):  # noqa: ANN001, ANN202
        self._clean_files(directory)
        return (directory,)
