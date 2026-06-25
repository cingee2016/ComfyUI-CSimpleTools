"""Workflow / utility nodes for ComfyUI-CSimpleTools.

Category: ``csimpletools/workflow``

Like the image nodes, these are scaffolding stubs. They wire up the full node
contract and use generic (``*`` / ``*`` ) types where the real behaviour is not
yet implemented, so they can be exercised by the offline test suite without a
running ComfyUI.
"""

from __future__ import annotations

import logging
import math
import os
import re
import time
from datetime import datetime

from csimpletools_nodes.utils import ImagePath

logger = logging.getLogger(__name__)

# Wildcard type accepted by ComfyUI — matches anything. Used for the generic
# routing / pass-through nodes below.
ANY = "*"
IMAGE = "IMAGE"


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
                "directory": ("STRING", {"default": "", "multiline": True}),
            },
        }

    def _count_images(self, directory):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the number of image files directly inside ``directory``.

        Returns ``0`` if the path does not exist or is not a directory so the
        node never crashes a running workflow on a bad path.
        """
        if not directory or not os.path.isdir(directory):
            return 0
        paths = ImagePath.collect_paths(directory, include_subdirectories=False)
        return len(paths)

    def count(self, directory):  # noqa: ANN001, ANN202
        return (directory, self._count_images(directory))


class CSimpleDirectoryImageGroup:
    """Task image files in a directory.

    Scans ``directory`` (non-recursively) and returns how many files match the
    accepted image extensions ``['.jpg', '.jpeg', '.png', '.webp']`` (case
    insensitive). Returns ``0`` for an empty directory or a path that is not a
    directory; this keeps workflows robust to missing/placeholder paths.

    Outputs:
    * ``directory`` — the input directory path, echoed back so downstream
      nodes can consume it.
    * ``count``    — number of matching image files.
    * ``groups`` — number of tasks to process.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING", "INT", "INT", "INT")
    RETURN_NAMES = ("directory", "count", "groups", "group_size")
    FUNCTION = "count"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"default": "", "multiline": True}),
                "group_size": ("INT", {"default": 20}),
            },
        }

    def _count_images(self, directory):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the number of image files directly inside ``directory``.

        Returns ``0`` if the path does not exist or is not a directory so the
        node never crashes a running workflow on a bad path.
        """
        if not directory or not os.path.isdir(directory):
            return 0
        paths = ImagePath.collect_paths(directory, include_subdirectories=False)
        return len(paths)

    def count(self, directory, group_size):  # noqa: ANN001, ANN202
        """Return the number of image files directly inside ``directory``.

        Returns ``0`` if the path does not exist or is not a directory so the
        node never crashes a running workflow on a bad path.
        """
        count = self._count_images(directory)
        groups = math.ceil(count / group_size)
        return (directory, count, groups, group_size)


class CSimpleLoopStep:
    """Task image files in a directory.

    Scans ``directory`` (non-recursively) and returns how many files match the
    accepted image extensions ``['.jpg', '.jpeg', '.png', '.webp']`` (case
    insensitive). Returns ``0`` for an empty directory or a path that is not a
    directory; this keeps workflows robust to missing/placeholder paths.

    Outputs:
    * ``from_index``    — number of matching image files.
    * ``to_index`` — number of tasks to process.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING", "INT", "INT", "INT", "INT")
    RETURN_NAMES = ("directory", "from_index", "to_index", "step", "step_size")
    FUNCTION = "count"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {"default": "", "multiline": False}),
                "step": ("INT", {"default": 0}),
                "step_size": ("INT", {"default": 20}),
            },
        }

    def count(self, directory, step, step_size):  # noqa: ANN001, ANN202
        """Return the number of image files directly inside ``directory``.

        Returns ``0`` if the path does not exist or is not a directory so the
        node never crashes a running workflow on a bad path.
        """
        from_index = step * step_size
        to_index = from_index + step_size - 1
        return (directory, from_index, to_index, step, step_size)


class CSimpleDirectoryClean:
    """Clear the files in a directory.

    Deletes every regular file directly inside ``directory`` (non-recursively —
    subdirectories and their contents are left untouched). The directory path is
    echoed back as the output so downstream nodes can consume it.

    Robustness: if ``directory`` does not exist or is not a directory, nothing
    is deleted and the path is returned unchanged — the node never raises, so a
    bad path can't crash a running workflow.

    This node has destructive side effects, so it must always re-execute:
    * ``OUTPUT_NODE = True`` — so ComfyUI keeps it in the execution graph even
      when its ``directory`` output isn't consumed downstream.
    * ``IS_CHANGED`` returns ``float("NaN")`` — ComfyUI caches node outputs by
      an input signature that includes ``IS_CHANGED``'s return value; nodes
      without ``IS_CHANGED`` get a constant key, so re-running the same
      ``directory`` (e.g. several Clean nodes with different but stable paths,
      or re-running the prompt) hits the cache and is *skipped* — files don't
      get cleaned again. NaN never equals itself, so the cache key never
      matches and the node always runs. This mirrors how ComfyUI's own
      side-effect nodes (e.g. SaveImage) opt out of caching.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("directory",)
    FUNCTION = "clean"
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, directory):  # noqa: ANN001, ANN206 - ComfyUI hook signature
        # float("NaN") != float("NaN") -> cache key never matches -> always re-execute.
        return float("NaN")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "directory": ("STRING", {}),
            },
        }

    # 兼容 Ctrl+B 系统Bypass自动直通
    def passthrough(self, directory):
        return (directory,)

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
        logger.info(f"Removed {removed} files from {directory}")
        return removed

    def clean(self, directory):  # noqa: ANN001, ANN202
        self._clean_files(directory)
        return (directory,)


class CSimpleFirstExistingDirectory:
    """Pick the first existing, non-empty directory among several candidates.

    Accepts up to five directory paths (``directory1``..``directory5``) and
    returns the first one — in slot order — that exists, is a directory, and is
    non-empty (contains at least one entry). Useful for falling back across
    candidate output/cache folders.

    Outputs:
    * ``directory`` — the matched path, or an empty string if none qualified.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("directory",)
    FUNCTION = "pick"
    NOT_IDEMPOTENT = True  # 双保险：标记节点非幂等，永久禁用缓存

    @classmethod
    def IS_CHANGED(cls, directory1="", directory2="", directory3="", directory4="", directory5=""):  # noqa: ANN001, ANN206
        # Existence/non-emptiness is checked against the live filesystem at run
        # time, but ComfyUI caches outputs by a key built from IS_CHANGED's
        # return value. Without this hook the key is a constant, so re-running
        # with unchanged directory strings hits the cache and returns a STALE
        # result (the previously-picked path) instead of re-checking the
        # filesystem. float("NaN") != float("NaN") -> key never matches -> the
        # existence check always runs fresh when execution reaches this node.
        return float("NaN")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "directory1": ("STRING", {"multiline": False, "lazy": True}),
                "directory2": ("STRING", {"multiline": False, "lazy": True}),
                "directory3": ("STRING", {"multiline": False, "lazy": True}),
                "directory4": ("STRING", {"multiline": False, "lazy": True}),
                "directory5": ("STRING", {"multiline": False, "lazy": True}),
            },
        }

    # 【关键修复】新增懒输入状态检查方法，告诉框架必须加载全部5个目录输入
    def check_lazy_status(self, directory1=None, directory2=None, directory3=None, directory4=None, directory5=None):
        return ["directory1", "directory2", "directory3", "directory4", "directory5"]

    def _is_usable_directory(self, directory):  # noqa: ANN001, ANN202 - pure seam
        """True iff ``directory`` exists, is a directory, and is non-empty.

        Returns ``False`` (never raises) for any non-path input — empty
        strings, ``None``, lists, or other values ComfyUI may feed from a
        wired-but-unexpected upstream output. A wired slot that arrives as a
        list (a common list-unrolling artifact) must not crash the node.
        """
        if not isinstance(directory, str) or not directory:
            return False
        if not os.path.isdir(directory):
            return False
        # any() short-circuits on the first entry — no need to scan everything.
        return any(True for _ in os.scandir(directory))

    def _pick_first(self, directories):  # noqa: ANN001, ANN202 - pure seam
        """Return the first usable directory in the iterable, else ``""``.

        Non-string entries (lists, ``None``) are skipped rather than raising.
        """
        for directory in directories:
            usable = self._is_usable_directory(directory)
            logger.info(f"Directory {directory} is usable: {usable}")
            if usable:
                return directory
        return ""

    def pick(self, directory1=None, directory2=None, directory3=None, directory4=None, directory5=None):  # noqa: ANN001, ANN202
        return (self._pick_first([directory1, directory2, directory3, directory4, directory5]),)


# ComfyUI wildcard / "any" type. Passing this through unchanged preserves the
# upstream value's real type end-to-end.
ANY = "*"


class CSimpleAnyPassthrough:
    """Pass one value through unchanged; expose 5 extra pins for ordering only.

    * ``value`` (any type) is returned verbatim, preserving its original type.
    * ``dependency1``..``dependency5`` (any type) are NOT consumed — they exist
      purely as wiring targets so you can force ComfyUI's execution order: any
      upstream node connected to one of these pins is guaranteed to run before
      this node (and therefore before whatever consumes ``value`` downstream).
      They are optional, so you only connect the ones you need.

    This is the classic "topology pin" pattern (cf. rgthree's Any Switch /
    KJNodes passthroughs), useful for sequencing nodes that have no data
    dependency between them (e.g. "save AFTER cleanup", "load AFTER a mkdir").
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "passthrough"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "value": (ANY, {}),
                "after_1": (ANY, {}),
                "after_2": (ANY, {}),
                "after_3": (ANY, {}),
                "after_4": (ANY, {}),
                "after_5": (ANY, {}),
            },
        }

    # @classmethod
    # def IS_CHANGED(cls, value, after_1, after_2, after_3, after_4, after_5=None):  # noqa: ANN001, ANN206
    #     # always re-execute (re-save) regardless of cached outputs
    #     return float("NaN")

    def passthrough(self, value=None, after_1=None, after_2=None, after_3=None, after_4=None, after_5=None):  # noqa: ANN001
        # dependency* are intentionally ignored; they only exist to create
        # edges in the execution graph. Returning value unchanged keeps the
        # upstream type intact.
        del after_1, after_2, after_3, after_4, after_5
        return (value,)


class CSimpleAnyReroute:
    """Pass a single value through unchanged, preserving its type.

    A minimal wildcard passthrough with just one ``value`` input and one
    ``value`` output — no topology pins. Use it to reroute/clean up wires
    without changing the data.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "reroute"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "value": (ANY, {}),
            },
        }

    def reroute(self, value=None):  # noqa: ANN001
        return (value,)


class CSimpleAnyRerouteNamed:
    """Pass a single value through unchanged, preserving its type and slot names.

    Identical to CSimpleAnyReroute, but the input and output slot names remain
    fixed as "value" and are not automatically updated based on the connected
    type. Use this when you need consistent slot naming regardless of what
    type is wired through.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "reroute"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "value": (ANY, {}),
            },
        }

    def reroute(self, value=None):  # noqa: ANN001
        return (value,)


class CSimpleFormattedString:
    """Format an optional value ``a`` and/or the current date/time into a string.

    A minimal take on the "Output Lists Combiner" pattern: a single ``format``
    template (single-line widget) plus an optional wired value ``a``. Two field
    names are recognised inside ``{...}`` placeholders:

    * ``{a}``       — substitute the wired ``a`` value via ``str.format``.
      ``{a:05d}`` / ``{a:.2f}`` / ``{a:#x}`` etc. (Python format specs) all work
      when ``a`` is a compatible type. Only honoured when ``a`` is connected.
    * ``{date:fmt}`` — substitute the current date/time formatted by Python
      ``strftime`` directives. ``fmt`` is the strftime format string, e.g.
      ``{date:%Y-%m-%d}`` -> ``"2026-06-21"``. Bare ``{date}`` (no spec) yields
      the default ISO timestamp ``"%Y-%m-%d %H:%M:%S"``. The ``:`` and the spec
      are required together; a lone ``{date:}`` is treated as the bare default.

    Mix freely, e.g. ``"run_{date:%Y%m%d_%H%M%S}_{a:03d}.png"``. Escape braces
    with ``{{...}}`` for literals.

    Behaviour by connection state:

    * **``a`` unwired** — only ``{date:...}`` substitution runs. The
      ``str.format`` step is skipped entirely, so a pure-date template like
      ``"{date:%Y-%m-%d}"`` returns just the timestamp (no stray ``"None"``).
    * **no ``{...}`` placeholders at all** — the format string is returned
      verbatim (useful as a constant / literal-text source).
    * **``a`` wired and template has ``{a}``** — full ``str.format`` runs after
      date expansion.

    Robustness: if the template is malformed, references an unknown field
    (e.g. ``{b}``), or applies a format spec incompatible with the value's type
    (e.g. ``{a:05d}`` on a string), the node returns the template unchanged
    rather than raising — so a bad template can never crash a running workflow.
    A bad strftime spec inside ``{date:...}`` is also swallowed: the offending
    placeholder is left verbatim and the rest of the template is still expanded.

    ``a`` is an *optional* wildcard (``*``) input — there is no text widget to
    type into, so it is only useful when wired. Wire an INT/FLOAT to use numeric
    format specs, or a STRING for plain insertion. ``date`` is resolved from the
    system clock at call time (it is not a user-visible input); pass an explicit
    ``datetime`` via the ``now`` argument only for deterministic unit testing.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("string",)
    FUNCTION = "format_string"

    # strftime format used when a {date} placeholder carries no spec.
    DEFAULT_DATE_FORMAT = "%Y-%m-%d"

    # Matches {date} and {date:...} placeholders. Field name is fixed to "date";
    # the spec (everything after the first colon) is captured without the colon.
    # The negative lookbehind ``(?<!\{)`` stops us from matching inside a
    # ``{{...}}`` str.format escape (e.g. ``{{date:%Y}}`` must stay literal).
    # Closing "}}" inside the spec (e.g. {date:%H%M%S} — no braces) is not an
    # issue because strftime specs never contain "}".
    _DATE_PLACEHOLDER_RE = re.compile(r"(?<!\{)\{date(?::([^{}]*))?\}")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "format": ("STRING", {"default": "{date:%Y-%m-%d}", "multiline": True}),
            },
            "optional": {
                # ``a`` is an optional wildcard: wire an INT/FLOAT/STRING to use
                # ``{a:fmt}`` substitutions. Like every wildcard slot in this
                # suite it lives under ``optional`` — a required wildcard input
                # left unwired breaks ComfyUI's graphToPrompt type resolution.
                "a": (ANY, {}),
            },
        }

    def _format_date_placeholders(self, template, now):  # noqa: ANN001, ANN202 - seam
        """Pre-expand ``{date}`` / ``{date:fmt}`` placeholders via ``strftime``.

        Each placeholder is replaced with ``now.strftime(fmt)`` where ``fmt`` is
        the captured spec, or the node's :attr:`DEFAULT_DATE_FORMAT` for a bare
        ``{date}``. A bad strftime spec (raises on formatting) leaves that
        placeholder verbatim — the rest of the template is still expanded, so
        one bad directive does not break the whole string. Never raises.
        """

        def repl(match):
            spec = match.group(1)
            # A bare {date} or {date:} (empty spec) both fall back to the
            # default timestamp format.
            fmt = spec if spec else self.DEFAULT_DATE_FORMAT
            try:
                return now.strftime(fmt)
            except (ValueError, TypeError):
                return match.group(0)  # leave the {date:...} literal on failure

        return self._DATE_PLACEHOLDER_RE.sub(repl, template)

    def _format(self, a, template, now=None):  # noqa: ANN001, ANN202 - pure seam
        """Substitute ``a`` and/or the current date/time into ``template``.

        ``{date:fmt}`` / ``{date}`` placeholders are always expanded via
        ``strftime`` against ``now`` (defaults to the current wall-clock time).
        When ``a`` is connected, ``str.format(a=...)`` then handles
        ``{a}`` / ``{a:fmt}``; when ``a`` is ``None`` (unwired) the
        ``str.format`` step is skipped entirely, so a pure-date template like
        ``"{date:%Y-%m-%d}"`` produces just the timestamp with no stray
        ``"None"``. A template with no placeholders at all is returned verbatim.

        Returns the *original* template unchanged on any formatting error (bad
        field name, incompatible format spec, stray ``{``), so the node never
        raises. Note the original template — not the date-expanded one — is
        returned, so a failed ``str.format`` never leaks an already-expanded
        date back to the user.
        """
        if now is None:
            now = datetime.now()
        expanded = self._format_date_placeholders(template, now)
        if a is None:
            return expanded
        try:
            return expanded.format(a=a)
        except (ValueError, IndexError, KeyError, TypeError, AttributeError):
            return template

    def format_string(self, format, a=None):  # noqa: ANN001, A002 - ComfyUI widget name
        return (self._format(a, format),)


class CSimpleFormattedStringAB:
    """Format an optional value ``a`` and/or the current date/time into a string.

    A minimal take on the "Output Lists Combiner" pattern: a single ``format``
    template (single-line widget) plus an optional wired value ``a``. Two field
    names are recognised inside ``{...}`` placeholders:

    * ``{a}``       — substitute the wired ``a`` value via ``str.format``.
      ``{a:05d}`` / ``{a:.2f}`` / ``{a:#x}`` etc. (Python format specs) all work
      when ``a`` is a compatible type. Only honoured when ``a`` is connected.
    * ``{date:fmt}`` — substitute the current date/time formatted by Python
      ``strftime`` directives. ``fmt`` is the strftime format string, e.g.
      ``{date:%Y-%m-%d}`` -> ``"2026-06-21"``. Bare ``{date}`` (no spec) yields
      the default ISO timestamp ``"%Y-%m-%d %H:%M:%S"``. The ``:`` and the spec
      are required together; a lone ``{date:}`` is treated as the bare default.

    Mix freely, e.g. ``"run_{date:%Y%m%d_%H%M%S}_{a:03d}.png"``. Escape braces
    with ``{{...}}`` for literals.

    Behaviour by connection state:

    * **``a`` unwired** — only ``{date:...}`` substitution runs. The
      ``str.format`` step is skipped entirely, so a pure-date template like
      ``"{date:%Y-%m-%d}"`` returns just the timestamp (no stray ``"None"``).
    * **no ``{...}`` placeholders at all** — the format string is returned
      verbatim (useful as a constant / literal-text source).
    * **``a`` wired and template has ``{a}``** — full ``str.format`` runs after
      date expansion.

    Robustness: if the template is malformed, references an unknown field
    (e.g. ``{b}``), or applies a format spec incompatible with the value's type
    (e.g. ``{a:05d}`` on a string), the node returns the template unchanged
    rather than raising — so a bad template can never crash a running workflow.
    A bad strftime spec inside ``{date:...}`` is also swallowed: the offending
    placeholder is left verbatim and the rest of the template is still expanded.

    ``a`` is an *optional* wildcard (``*``) input — there is no text widget to
    type into, so it is only useful when wired. Wire an INT/FLOAT to use numeric
    format specs, or a STRING for plain insertion. ``date`` is resolved from the
    system clock at call time (it is not a user-visible input); pass an explicit
    ``datetime`` via the ``now`` argument only for deterministic unit testing.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("string",)
    FUNCTION = "format_string"

    # strftime format used when a {date} placeholder carries no spec.
    DEFAULT_DATE_FORMAT = "%Y-%m-%d"

    # Matches {date} and {date:...} placeholders. Field name is fixed to "date";
    # the spec (everything after the first colon) is captured without the colon.
    # The negative lookbehind ``(?<!\{)`` stops us from matching inside a
    # ``{{...}}`` str.format escape (e.g. ``{{date:%Y}}`` must stay literal).
    # Closing "}}" inside the spec (e.g. {date:%H%M%S} — no braces) is not an
    # issue because strftime specs never contain "}".
    _DATE_PLACEHOLDER_RE = re.compile(r"(?<!\{)\{date(?::([^{}]*))?\}")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "format": ("STRING", {"default": "{date:%Y-%m-%d}", "multiline": True}),
            },
            "optional": {
                # ``a`` is an optional wildcard: wire an INT/FLOAT/STRING to use
                # ``{a:fmt}`` substitutions. Like every wildcard slot in this
                # suite it lives under ``optional`` — a required wildcard input
                # left unwired breaks ComfyUI's graphToPrompt type resolution.
                "a": (ANY, {}),
                "b": (ANY, {}),
            },
        }

    def _format_date_placeholders(self, template, now):  # noqa: ANN001, ANN202 - seam
        """Pre-expand ``{date}`` / ``{date:fmt}`` placeholders via ``strftime``.

        Each placeholder is replaced with ``now.strftime(fmt)`` where ``fmt`` is
        the captured spec, or the node's :attr:`DEFAULT_DATE_FORMAT` for a bare
        ``{date}``. A bad strftime spec (raises on formatting) leaves that
        placeholder verbatim — the rest of the template is still expanded, so
        one bad directive does not break the whole string. Never raises.
        """

        def repl(match):
            spec = match.group(1)
            # A bare {date} or {date:} (empty spec) both fall back to the
            # default timestamp format.
            fmt = spec if spec else self.DEFAULT_DATE_FORMAT
            try:
                return now.strftime(fmt)
            except (ValueError, TypeError):
                return match.group(0)  # leave the {date:...} literal on failure

        return self._DATE_PLACEHOLDER_RE.sub(repl, template)

    def _format(self, a, b, template, now=None):  # noqa: ANN001, ANN202 - pure seam
        """Substitute ``a`` and/or the current date/time into ``template``.

        ``{date:fmt}`` / ``{date}`` placeholders are always expanded via
        ``strftime`` against ``now`` (defaults to the current wall-clock time).
        When ``a`` is connected, ``str.format(a=...)`` then handles
        ``{a}`` / ``{a:fmt}``; when ``a`` is ``None`` (unwired) the
        ``str.format`` step is skipped entirely, so a pure-date template like
        ``"{date:%Y-%m-%d}"`` produces just the timestamp with no stray
        ``"None"``. A template with no placeholders at all is returned verbatim.

        Returns the *original* template unchanged on any formatting error (bad
        field name, incompatible format spec, stray ``{``), so the node never
        raises. Note the original template — not the date-expanded one — is
        returned, so a failed ``str.format`` never leaks an already-expanded
        date back to the user.
        """
        if now is None:
            now = datetime.now()
        expanded = self._format_date_placeholders(template, now)
        if a is not None and b is not None:
            try:
                return expanded.format(a=a, b=b)
            except (ValueError, IndexError, KeyError, TypeError, AttributeError):
                return template
        if a is not None:
            try:
                return expanded.format(a=a)
            except (ValueError, IndexError, KeyError, TypeError, AttributeError):
                return template
        if b is not None:
            try:
                return expanded.format(b=b)
            except (ValueError, IndexError, KeyError, TypeError, AttributeError):
                return template
        return expanded

    def format_string(self, format, a=None, b=None):  # noqa: ANN001, A002 - ComfyUI widget name
        return (self._format(a, b, format),)


class CSimpleTimestamp:
    """Output the current Unix timestamp as a float.

    Returns the seconds since the Unix epoch (1970-01-01 00:00:00 UTC) as a
    floating-point number. The value is resolved at execution time, so the
    node always re-executes and never caches the same output across runs.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = (
        "FLOAT",
        "FLOAT",
    )
    RETURN_NAMES = ("time", "avg_time")
    FUNCTION = "get_timestamp"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {},
            "optional": {
                "from_time": ("FLOAT", {"default": 0.0}),
                "times": ("INT", {"default": 0}),
            },
        }

    @classmethod
    def IS_CHANGED(cls, from_time=0.0, times=0):  # noqa: ANN001, ANN206
        # Always return a new value so the node always re-executes.
        return float("NaN")

    def get_timestamp(self, from_time=0.0, times=0):  # noqa: ANN001
        t1 = time.time() - from_time
        t2 = t1 / (times + 1)
        if from_time > 0.0:
            logger.info(f"总耗时: {t1}, 平均耗时: {t2}")
        return (t1, t2)


class CSimpleShowTextList:
    """Display every incoming text as one multi-line block.

    Accepts a single text or a text *list* (several STRING outputs wired into the
    same ``text`` input — ComfyUI bundles them into one call thanks to
    ``INPUT_IS_LIST``). All items are joined with newlines; the merged multi-line
    string is shown in the frontend results panel and emitted verbatim on the
    ``text`` output port for downstream nodes to consume.

    Like ComfyUI's own display nodes it is an ``OUTPUT_NODE`` (so it always stays
    in the execution graph even when its output isn't consumed) and returns the
    text under the ``ui`` field for rendering.
    """

    CATEGORY = "csimpletools/workflow"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("text",)
    FUNCTION = "show"
    OUTPUT_NODE = True
    # Receive every wired STRING in a single call as a list rather than being
    # invoked once per item — so we can merge the whole list into one string.
    INPUT_IS_LIST = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "text": ("STRING", {"forceInput": True}),
            },
        }

    def _normalize(self, text):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return a flat list of strings from the raw ``text`` input.

        With ``INPUT_IS_LIST`` set, ``text`` arrives as a Python list (one entry
        per connected STRING output); a lone ``None``/missing entry is dropped,
        and any non-string item is coerced via ``str()`` so the node never
        crashes on unexpected upstream types. A bare scalar (defensive — in case
        ComfyUI ever hands a single value) is wrapped into a 1-element list.
        """
        if text is None:
            return []
        if isinstance(text, (list, tuple)):
            items = []
            for item in text:
                if item is None:
                    continue
                items.append(item if isinstance(item, str) else str(item))
            return items
        return [text if isinstance(text, str) else str(text)]

    def _merge(self, text):  # noqa: ANN001, ANN202 - pure seam for testing
        """Join all text items with newlines into a single multi-line string."""
        return "\n".join(self._normalize(text))

    def show(self, text):  # noqa: ANN001, ANN202
        merged = self._merge(text)
        # ``ui.text`` is rendered by the frontend extension (web/js/) into a
        # read-only text block; we pass the full merged string so multi-line
        # items keep their internal newlines intact. ``result`` carries the
        # same merged string onto the ``text`` output port.
        return {"ui": {"text": merged}, "result": (merged,)}
