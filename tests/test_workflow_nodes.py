"""Tests for the workflow / utility nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* Directory image counting behaviour of CSimpleDirectoryImageCount.
* Directory file clearing behaviour of CSimpleDirectoryClean.
* First-existing-directory selection of CSimpleFirstExistingDirectory.
* Any-type passthrough + topology pins of CSimpleAnyPassthrough.
* Parameter validation / robustness for bad paths.
"""

import os
from datetime import datetime

import pytest

from csimpletools_nodes.workflow_nodes import (
    CSimpleAnyPassthrough,
    CSimpleDirectoryClean,
    CSimpleDirectoryImageCount,
    CSimpleDirectoryImageGroup,
    CSimpleFirstExistingDirectory,
    CSimpleFormattedString,
    CSimpleShowTextList,
)


class TestCSimpleDirectoryImageCount:
    NODE = CSimpleDirectoryImageCount
    IMAGE_EXTS = [".jpg", ".jpeg", ".png", ".webp"]

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING", "INT")

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("directory", "count")

    def test_function_name(self):
        assert self.NODE.FUNCTION == "count"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert "directory" in required
        assert required["directory"][0] == "STRING"

    # -- helpers ------------------------------------------------------------
    def _make_images(self, dir_path, names):
        for name in names:
            (dir_path / name).write_bytes(b"")

    # -- behaviour ----------------------------------------------------------
    def test_count_mixed_extensions(self, tmp_path):
        self._make_images(tmp_path, ["a.jpg", "b.JPEG", "c.png", "d.webp", "e.txt", "f.gif"])
        directory, count = self.NODE().count(str(tmp_path))
        assert count == 4
        assert directory == str(tmp_path)

    def test_count_case_insensitive(self, tmp_path):
        self._make_images(tmp_path, ["A.JPG", "B.Png", "C.WebP"])
        directory, count = self.NODE().count(str(tmp_path))
        assert count == 3
        assert directory == str(tmp_path)

    def test_count_empty_directory(self, tmp_path):
        directory, count = self.NODE().count(str(tmp_path))
        assert count == 0
        assert directory == str(tmp_path)

    def test_count_ignores_non_image_files(self, tmp_path):
        self._make_images(tmp_path, ["readme.txt", "data.json", "notes.md"])
        directory, count = self.NODE().count(str(tmp_path))
        assert count == 0
        assert directory == str(tmp_path)

    def test_count_nonexistent_directory_returns_zero(self):
        bad = "/definitely/does/not/exist/xyz123"
        directory, count = self.NODE().count(bad)
        assert count == 0
        # the directory input is echoed back even for a path that doesn't exist
        assert directory == bad

    def test_count_empty_string_returns_zero(self):
        directory, count = self.NODE().count("")
        assert count == 0
        assert directory == ""

    def test_count_file_path_returns_zero(self, tmp_path):
        # a path that exists but is a file, not a directory
        file_path = tmp_path / "not_a_dir.jpg"
        file_path.write_bytes(b"")
        directory, count = self.NODE().count(str(file_path))
        assert count == 0
        assert directory == str(file_path)

    def test_count_non_recursive(self, tmp_path):
        # images in the top dir should be counted...
        self._make_images(tmp_path, ["top.png"])
        # ...but images in a nested subdir should NOT.
        sub = tmp_path / "sub"
        sub.mkdir()
        self._make_images(sub, ["nested.png", "nested.jpg"])
        directory, count = self.NODE().count(str(tmp_path))
        assert count == 1
        assert directory == str(tmp_path)

    def test_count_returns_tuple(self, tmp_path):
        result = self.NODE().count(str(tmp_path))
        assert isinstance(result, tuple)
        assert len(result) == 2


class TestCSimpleDirectoryImageGroup:
    NODE = CSimpleDirectoryImageGroup

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING", "INT", "INT", "INT")

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("directory", "count", "groups", "group_size")

    def test_function_name(self):
        assert self.NODE.FUNCTION == "count"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert required["directory"][0] == "STRING"
        assert required["group_size"][0] == "INT"

    def test_group_size_min_is_1(self):
        # group_size = 0 would raise ZeroDivisionError in ceil(count / group_size)
        options = self.NODE.INPUT_TYPES()["required"]["group_size"][1]
        assert options["default"] == 20
        assert options["min"] == 1

    # -- helpers ------------------------------------------------------------
    def _make_images(self, dir_path, names):
        for name in names:
            (dir_path / name).write_bytes(b"")

    # -- behaviour ----------------------------------------------------------
    def test_count_exact_multiple(self, tmp_path):
        self._make_images(tmp_path, [f"{i}.png" for i in range(40)])
        result = self.NODE().count(str(tmp_path), 20)
        assert result == (str(tmp_path), 40, 2, 20)

    def test_count_partial_last_group_rounds_up(self, tmp_path):
        self._make_images(tmp_path, [f"{i}.png" for i in range(45)])
        _directory, count, groups, _group_size = self.NODE().count(str(tmp_path), 20)
        assert (count, groups) == (45, 3)

    def test_count_empty_directory_gives_zero_groups(self, tmp_path):
        _directory, count, groups, _group_size = self.NODE().count(str(tmp_path), 20)
        assert (count, groups) == (0, 0)

    def test_count_echoes_directory_and_group_size(self, tmp_path):
        self._make_images(tmp_path, ["a.png"])
        directory, _count, groups, group_size = self.NODE().count(str(tmp_path), 1)
        assert directory == str(tmp_path)
        assert (groups, group_size) == (1, 1)

    def test_count_returns_tuple(self, tmp_path):
        result = self.NODE().count(str(tmp_path), 20)
        assert isinstance(result, tuple)
        assert len(result) == 4


class TestCSimpleDirectoryClean:
    NODE = CSimpleDirectoryClean

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("directory",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "clean"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert "directory" in required
        assert required["directory"][0] == "STRING"

    def test_is_output_node(self):
        # ComfyUI only runs side-effect leaf nodes whose OUTPUT_NODE is True;
        # CSimpleDirectoryClean deletes files, so it MUST be marked as one or
        # it gets pruned from the execution graph and never runs.
        assert self.NODE.OUTPUT_NODE is True

    def test_is_changed_always_force_rerun(self):
        # ComfyUI caches outputs by a key built from the IS_CHANGED return value.
        # NaN != NaN, so returning it makes the key never match a cached entry,
        # forcing the node to re-execute on every run (it deletes files, so it
        # must not be skipped even when the directory string is unchanged).
        import math

        value = self.NODE.IS_CHANGED("/some/dir")
        assert isinstance(value, float)
        assert math.isnan(value)
        # NaN is never equal to itself — the cache-invalidation contract.
        assert value != value

    # -- helpers ------------------------------------------------------------
    def _make_files(self, dir_path, names):
        for name in names:
            (dir_path / name).write_bytes(b"data")

    # -- behaviour ----------------------------------------------------------
    def test_clean_removes_all_files(self, tmp_path):
        self._make_files(tmp_path, ["a.jpg", "b.png", "c.txt"])
        (result,) = self.NODE().clean(str(tmp_path))
        assert result == str(tmp_path)
        assert [p.name for p in tmp_path.iterdir()] == []

    def test_clean_keeps_subdirectories(self, tmp_path):
        # files directly in the dir...
        self._make_files(tmp_path, ["top1.jpg", "top2.png"])
        # ...plus a subdirectory with its own files
        sub = tmp_path / "sub"
        sub.mkdir()
        self._make_files(sub, ["nested.jpg", "nested.png"])
        (result,) = self.NODE().clean(str(tmp_path))
        assert result == str(tmp_path)
        # top-level files removed, subdir preserved with its contents intact
        assert (tmp_path / "sub").is_dir()
        assert sorted(p.name for p in (tmp_path / "sub").iterdir()) == ["nested.jpg", "nested.png"]

    def test_clean_empty_directory(self, tmp_path):
        (result,) = self.NODE().clean(str(tmp_path))
        assert result == str(tmp_path)
        assert [p.name for p in tmp_path.iterdir()] == []

    def test_clean_nonexistent_directory_returns_path(self):
        bad = "/definitely/does/not/exist/xyz123"
        (result,) = self.NODE().clean(bad)
        # path is echoed back; nothing raised
        assert result == bad

    def test_clean_empty_string_returns_empty(self):
        (result,) = self.NODE().clean("")
        assert result == ""

    def test_clean_file_path_returns_path(self, tmp_path):
        # a path that exists but is a file, not a directory
        file_path = tmp_path / "not_a_dir.jpg"
        file_path.write_bytes(b"x")
        (result,) = self.NODE().clean(str(file_path))
        assert result == str(file_path)
        # the file itself is untouched (it's not a directory)
        assert file_path.exists()

    def test_clean_file_count_helper(self, tmp_path):
        # exercise the _clean_files seam directly: returns number removed
        self._make_files(tmp_path, ["a.jpg", "b.png", "c.txt"])
        removed = self.NODE()._clean_files(str(tmp_path))
        assert removed == 3
        assert [p.name for p in tmp_path.iterdir()] == []

    def test_clean_skips_files_that_cannot_be_removed(self, tmp_path, monkeypatch):
        # if os.remove raises OSError, the file is skipped (not counted) but no error escapes
        self._make_files(tmp_path, ["a.jpg", "b.png"])
        original_remove = os.remove

        def flaky_remove(path):
            if str(path).endswith("a.jpg"):
                raise OSError("simulated permission error")
            original_remove(path)

        monkeypatch.setattr("csimpletools_nodes.workflow_nodes.os.remove", flaky_remove)
        removed = self.NODE()._clean_files(str(tmp_path))
        # only b.png was removed; a.jpg was skipped due to OSError
        assert removed == 1
        assert (tmp_path / "a.jpg").exists()
        assert not (tmp_path / "b.png").exists()

    def test_clean_returns_tuple(self, tmp_path):
        result = self.NODE().clean(str(tmp_path))
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleFirstExistingDirectory:
    NODE = CSimpleFirstExistingDirectory

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("directory",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "pick"

    def test_is_changed_forces_rerun(self):
        # The node checks the live filesystem, but ComfyUI caches outputs by a
        # key built from IS_CHANGED's return value. Without this hook, re-running
        # with unchanged directory strings would hit the cache and return a stale
        # (previously-picked) path. NaN != NaN -> key never matches -> the
        # existence check always runs fresh when execution reaches this node.
        import math

        value = self.NODE.IS_CHANGED("/a", "/b", "/c", "/d", "/e")
        assert isinstance(value, float)
        assert math.isnan(value)
        assert value != value  # NaN != NaN: cache-invalidation contract

    def test_input_types_structure(self):
        optional = self.NODE.INPUT_TYPES()["optional"]
        assert {"directory1", "directory2", "directory3", "directory4", "directory5"} <= set(optional)
        for slot in ("directory1", "directory2", "directory3", "directory4", "directory5"):
            assert optional[slot][0] == "STRING"

    # -- helpers ------------------------------------------------------------
    def _non_empty_dir(self, tmp_path, name):
        d = tmp_path / name
        d.mkdir()
        (d / "placeholder.txt").write_bytes(b"")
        return str(d)

    def _empty_dir(self, tmp_path, name):
        d = tmp_path / name
        d.mkdir()
        return str(d)

    # -- behaviour ----------------------------------------------------------
    def test_pick_first_when_first_is_usable(self, tmp_path):
        first = self._non_empty_dir(tmp_path, "first")
        second = self._non_empty_dir(tmp_path, "second")
        (result,) = self.NODE().pick(first, second, "", "", "")
        assert result == first

    def test_pick_falls_through_to_second(self, tmp_path):
        first = "/does/not/exist/aaa"
        second = self._non_empty_dir(tmp_path, "second")
        (result,) = self.NODE().pick(first, second, "", "", "")
        assert result == second

    def test_pick_falls_through_to_third(self, tmp_path):
        first = "/does/not/exist/aaa"
        second = self._empty_dir(tmp_path, "empty")  # exists but empty -> skipped
        third = self._non_empty_dir(tmp_path, "third")
        (result,) = self.NODE().pick(first, second, third, "", "")
        assert result == third

    def test_pick_falls_through_to_fourth(self, tmp_path):
        # slots 1-3 unusable, slot 4 is the first filled one
        fourth = self._non_empty_dir(tmp_path, "fourth")
        (result,) = self.NODE().pick("/no/aaa", "", self._empty_dir(tmp_path, "e"), fourth, "")
        assert result == fourth

    def test_pick_falls_through_to_fifth(self, tmp_path):
        # slots 1-4 unusable, slot 5 is the first filled one
        fifth = self._non_empty_dir(tmp_path, "fifth")
        (result,) = self.NODE().pick("/no/aaa", "", self._empty_dir(tmp_path, "e"), "/no/bbb", fifth)
        assert result == fifth

    def test_pick_skips_empty_directories(self, tmp_path):
        empty1 = self._empty_dir(tmp_path, "e1")
        empty2 = self._empty_dir(tmp_path, "e2")
        filled = self._non_empty_dir(tmp_path, "filled")
        (result,) = self.NODE().pick(empty1, empty2, filled, "", "")
        assert result == filled

    def test_pick_skips_non_directory_paths(self, tmp_path):
        file_path = tmp_path / "a_file.txt"
        file_path.write_bytes(b"x")
        filled = self._non_empty_dir(tmp_path, "filled")
        (result,) = self.NODE().pick(str(file_path), filled, "", "", "")
        assert result == filled

    def test_is_usable_directory_rejects_non_string_inputs(self, tmp_path):
        # wired inputs can arrive as lists/None (ComfyUI list-unrolling artifacts);
        # the node must NOT raise — it must treat them as "not usable" and move on.
        node = self.NODE()
        assert node._is_usable_directory(None) is False
        assert node._is_usable_directory(["/some/path"]) is False  # list, not string
        assert node._is_usable_directory(123) is False
        assert node._is_usable_directory("") is False

    def test_pick_skips_non_string_slots_and_picks_real_one(self, tmp_path):
        # a list in slot 1, None in slot 2, a real filled dir in slot 3
        filled = self._non_empty_dir(tmp_path, "filled")
        (result,) = self.NODE().pick(["/some/path"], None, filled, "", "")
        assert result == filled

    def test_pick_all_non_string_slots_returns_empty(self):
        # previously this raised TypeError on the list input; now returns "" safely
        (result,) = self.NODE().pick(["/a"], None, 42, "", "")
        assert result == ""

    def test_pick_real_dir_wrapped_in_list_is_not_matched(self, tmp_path):
        # even if a real path is wrapped in a list, it is NOT treated as usable
        # (it's not a string) — this is the safe, deterministic behavior.
        filled = self._non_empty_dir(tmp_path, "filled")
        (result,) = self.NODE().pick([filled], "", "", "", "")
        assert result == ""

    def test_pick_returns_empty_when_none_usable(self, tmp_path):
        (result,) = self.NODE().pick("/no/aaa", "/no/bbb", "/no/ccc", "/no/ddd", "/no/eee")
        assert result == ""

    def test_pick_all_empty_returns_empty(self, tmp_path):
        e1 = self._empty_dir(tmp_path, "e1")
        e2 = self._empty_dir(tmp_path, "e2")
        e3 = self._empty_dir(tmp_path, "e3")
        e4 = self._empty_dir(tmp_path, "e4")
        e5 = self._empty_dir(tmp_path, "e5")
        (result,) = self.NODE().pick(e1, e2, e3, e4, e5)
        assert result == ""

    def test_pick_all_blank_strings(self):
        (result,) = self.NODE().pick("", "", "", "", "")
        assert result == ""

    def test_pick_empty_string_slot_is_skipped(self, tmp_path):
        # blank slot 1 should be skipped, slot 2 picked
        filled = self._non_empty_dir(tmp_path, "filled")
        (result,) = self.NODE().pick("", filled, "", "", "")
        assert result == filled

    def test_pick_is_usable_directory_helper(self, tmp_path):
        node = self.NODE()
        filled = self._non_empty_dir(tmp_path, "filled")
        empty = self._empty_dir(tmp_path, "empty")
        assert node._is_usable_directory(filled) is True
        assert node._is_usable_directory(empty) is False
        assert node._is_usable_directory("/no/such/path") is False
        assert node._is_usable_directory("") is False

    def test_pick_returns_tuple(self, tmp_path):
        result = self.NODE().pick("", "", "", "", "")
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleAnyPassthrough:
    NODE = CSimpleAnyPassthrough

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("*",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("value",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "passthrough"

    def test_input_types_structure(self):
        input_types = self.NODE.INPUT_TYPES()
        optional = input_types["optional"]
        # value is the passthrough input, wildcard type
        assert optional["value"][0] == "*"
        # after_1..5 are the optional topology pins, wildcard type
        assert {"after_1", "after_2", "after_3", "after_4", "after_5"} <= set(optional)
        for slot in ("after_1", "after_2", "after_3", "after_4", "after_5"):
            assert optional[slot][0] == "*"

    # -- behaviour ----------------------------------------------------------
    @pytest.mark.parametrize("value", [42, "a string", 3.14, True, None, [1, 2, 3], {"k": "v"}])
    def test_passthrough_returns_value_unchanged(self, value):
        (result,) = self.NODE().passthrough(value)
        # identical object/value and type preserved
        assert result == value
        assert type(result) is type(value)

    def test_passthrough_preserves_object_identity(self):
        obj = object()
        (result,) = self.NODE().passthrough(obj)
        assert result is obj  # exact same object, not a copy

    def test_passthrough_preserves_tensor(self):
        import torch

        t = torch.zeros(2, 2, 3)
        (result,) = self.NODE().passthrough(t)
        assert result is t

    def test_dependencies_are_ignored(self):
        # dependency* are topology pins; passing them must not change the output
        (result,) = self.NODE().passthrough("keep_me", "dep1", "dep2", "dep3", "dep4", "dep5")
        assert result == "keep_me"

    def test_dependencies_default_none(self):
        # value-only call works; dependencies default to None and are ignored
        (result,) = self.NODE().passthrough(123)
        assert result == 123

    def test_passthrough_returns_tuple(self):
        result = self.NODE().passthrough("x")
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleFormattedString:
    NODE = CSimpleFormattedString

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("string",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "format_string"

    def test_input_types_structure(self):
        it = self.NODE.INPUT_TYPES()
        required = it["required"]
        # `format` is a required widget (multi-line STRING)...
        fmt = required["format"]
        assert fmt[0] == "STRING"
        # ...default is a date template, and the widget is multi-line.
        assert fmt[1]["default"] == "{date:%Y-%m-%d}"
        assert fmt[1].get("multiline") is True
        # `input_count` decides how many lettered slots take part; it can never
        # exceed the number of letters declared.
        count = required["input_count"]
        assert count[0] == "INT"
        assert count[1]["default"] == 1
        assert count[1]["min"] == 0
        assert count[1]["max"] == 26
        # ...while the letters are OPTIONAL wildcard slots so they can be left
        # unwired without breaking ComfyUI's graphToPrompt type resolution.
        assert list(it["optional"]) == list("abcdefghijklmnopqrstuvwxyz")
        assert all(spec == ("*", {}) for spec in it["optional"].values())

    # -- behaviour: plain substitution -------------------------------------
    @pytest.mark.parametrize(
        "a, template, expected",
        [
            (42, "{a}", "42"),
            (3.14, "{a}", "3.14"),
            ("hello", "{a}", "hello"),
            (True, "{a}", "True"),
        ],
    )
    def test_plain_substitution(self, a, template, expected):
        (result,) = self.NODE().format_string(template, 1, a=a)
        assert result == expected

    def test_default_template_uses_brace_a(self):
        # the widget default just inserts a verbatim
        (result,) = self.NODE().format_string("{a}", 1, a=7)
        assert result == "7"

    # -- behaviour: numeric format specs -----------------------------------
    @pytest.mark.parametrize(
        "a, template, expected",
        [
            (5, "{a:05d}", "00005"),
            (42, "img_{a:03d}.png", "img_042.png"),
            (3.14159, "{a:.2f}", "3.14"),
            (255, "{a:#x}", "0xff"),
        ],
    )
    def test_numeric_format_specs(self, a, template, expected):
        (result,) = self.NODE().format_string(template, 1, a=a)
        assert result == expected

    def test_embedding_in_larger_string(self):
        (result,) = self.NODE().format_string("prefix_{a}_suffix", 1, a="cat")
        assert result == "prefix_cat_suffix"

    # -- behaviour: literal braces & escapes -------------------------------
    def test_escaped_braces_are_literal(self):
        (result,) = self.NODE().format_string("{{not a field}} {a}", 1, a=1)
        assert result == "{not a field} 1"

    def test_template_without_field_is_unchanged(self):
        (result,) = self.NODE().format_string("no field here", 1, a=1)
        assert result == "no field here"

    # -- behaviour: error robustness (never raise) -------------------------
    @pytest.mark.parametrize(
        "a, template",
        [
            # references a letter that is not wired
            (1, "{b}"),
            # stray single brace -> ValueError
            (1, "{a"),
            # format spec incompatible with the value's type
            ("text", "{a:05d}"),
            # float spec on an int is actually fine in Python, but a numeric
            # spec on a non-numeric must not crash
            ("text", "{a:.2f}"),
        ],
    )
    def test_bad_template_returns_template_unchanged(self, a, template):
        (result,) = self.NODE().format_string(template, 1, a=a)
        assert result == template

    def test_format_never_raises(self):
        node = self.NODE()
        # exhaustive stress: a wide mix of values and templates must never raise
        cases = [
            (None, "{a}"),
            (None, "{a:05d}"),
            ([1, 2, 3], "{a}"),
            ({"k": "v"}, "{a}"),
            (object(), "{a}"),
        ]
        for a, template in cases:
            (result,) = node.format_string(template, 1, a=a)
            assert isinstance(result, str)

    # -- behaviour: helper seam --------------------------------------------
    def test_format_helper_direct(self):
        node = self.NODE()
        assert node._format("{a:05d}", 1, {"a": 5}) == "00005"
        # bad template -> template unchanged
        assert node._format("{b}", 1, {"a": 1}) == "{b}"

    def test_format_returns_tuple(self):
        result = self.NODE().format_string("{a}", 1, a=1)
        assert isinstance(result, tuple)
        assert len(result) == 1

    # -- behaviour: input_count & several letters --------------------------
    def test_several_letters_substituted(self):
        node = self.NODE()
        result = node._format("{a}-{b}-{c}", 3, {"a": 1, "b": "x", "c": 2.5}, now=self.NOW)
        assert result == "1-x-2.5"

    def test_letter_beyond_input_count_is_ignored(self):
        node = self.NODE()
        # `b` arrives wired but input_count = 1 -> not supplied to str.format,
        # so the unknown field makes the template come back unchanged.
        assert node._format("{b}", 1, {"a": 1, "b": 2}) == "{b}"
        assert node._format("{b}", 2, {"a": 1, "b": 2}) == "2"

    def test_enabled_but_unwired_letters_skip_strformat(self):
        node = self.NODE()
        # input_count = 2 with nothing wired -> str.format is skipped entirely
        assert node._format("{a}_{b}", 2, {}, now=self.NOW) == "{a}_{b}"

    def test_partially_wired_letters(self):
        node = self.NODE()
        # a wired, b unwired: {b} still raises -> original template returned
        assert node._format("{a}{b}", 2, {"a": 7}) == "{a}{b}"
        assert node._format("{a}", 2, {"a": 7}) == "7"

    def test_enabled_values_follow_the_alphabet(self):
        node = self.NODE()
        values = {name: i for i, name in enumerate("abcdefghijklmnopqrstuvwxyz")}
        assert node._enabled_values(3, values) == {"a": 0, "b": 1, "c": 2}
        assert node._enabled_values(0, values) == {}
        assert node._enabled_values(26, values) == values

    def test_enabled_values_drop_unwired_letters(self):
        node = self.NODE()
        assert node._enabled_values(3, {"b": 2}) == {"b": 2}

    def test_input_count_is_clamped(self):
        node = self.NODE()
        assert node._enabled_values(99, {"a": 1, "z": 26}) == {"a": 1, "z": 26}
        assert node._enabled_values(-3, {"a": 1}) == {}
        assert node._enabled_values("x", {"a": 1}) == {}
        assert node._enabled_values(None, {"a": 1}) == {}

    # -- behaviour: optional `a` (unwired defaults to None) ----------------
    def test_a_unwired_date_only_template(self):
        # the most common unwired case: a date-only template, no `a` connection
        node = self.NODE()
        assert node._format("{date:%Y}", 1, {}, now=self.NOW) == "2026"

    def test_a_unwired_no_strformat_None_leak(self):
        # with a unwired, str.format is SKIPPED entirely -> a pure {a} template
        # is returned verbatim (no "None" leak).
        node = self.NODE()
        assert node._format("{a}", 1, {}, now=self.NOW) == "{a}"

    def test_a_unwired_no_placeholder_returns_template_verbatim(self):
        # a literal template with no placeholders and no `a` -> returned as-is
        node = self.NODE()
        assert node._format("just plain text", 1, {}, now=self.NOW) == "just plain text"

    def test_a_unwired_date_and_literal_mix(self):
        # date expands, surrounding literal text preserved, no str.format step
        node = self.NODE()
        assert node._format("img_{date:%Y%m%d}.png", 1, {}, now=self.NOW) == "img_20260621.png"

    # -- behaviour: date / strftime placeholders ---------------------------
    # date substitution is time-dependent, so we inject a fixed `now` via the
    # _format(_now=...) seam for deterministic assertions.
    NOW = datetime(2026, 6, 21, 14, 30, 45)

    def test_date_strftime_spec(self):
        # default input_count with nothing wired: only the date is substituted
        (result,) = self.NODE().format_string("{date:%Y-%m-%d}", 1)
        # no injection here — just confirm it produces today's date string and
        # contains the expected separators. Full determinism is covered below.
        assert len(result) == 10
        assert result[4] == "-" and result[7] == "-"

    def test_date_strftime_spec_deterministic(self):
        node = self.NODE()
        assert node._format("{date:%Y-%m-%d}", 1, {"a": 0}, now=self.NOW) == "2026-06-21"
        assert node._format("{date:%H:%M:%S}", 1, {"a": 0}, now=self.NOW) == "14:30:45"
        assert node._format("{date:%Y%m%d_%H%M%S}", 1, {"a": 0}, now=self.NOW) == "20260621_143045"

    def test_date_bare_uses_default_format(self):
        node = self.NODE()
        # bare {date} -> DEFAULT_DATE_FORMAT ("%Y-%m-%d")
        assert node._format("{date}", 1, {"a": 0}, now=self.NOW) == "2026-06-21"

    def test_date_empty_spec_treated_as_bare(self):
        node = self.NODE()
        # {date:} (colon, empty spec) collapses to the bare default too
        assert node._format("{date:}", 1, {"a": 0}, now=self.NOW) == "2026-06-21"

    def test_date_and_a_combined(self):
        node = self.NODE()
        result = node._format("run_{date:%Y%m%d}_{a:03d}.png", 1, {"a": 42}, now=self.NOW)
        assert result == "run_20260621_042.png"

    def test_date_preserves_surrounding_text(self):
        node = self.NODE()
        result = node._format("before {date:%Y} after", 1, {"a": 0}, now=self.NOW)
        assert result == "before 2026 after"

    def test_date_multiple_placeholders(self):
        node = self.NODE()
        result = node._format("{date:%Y}-{date:%m}-{date:%d}", 1, {"a": 0}, now=self.NOW)
        assert result == "2026-06-21"

    def test_date_does_not_clash_with_a_strformat(self):
        # {date:...} uses strftime, {a:...} uses str.format — the two must not
        # interfere with each other in the same template.
        node = self.NODE()
        result = node._format("{a:.2f} @ {date:%Y}", 1, {"a": 3.14159}, now=self.NOW)
        assert result == "3.14 @ 2026"

    def test_date_escaped_braces_stay_literal(self):
        # {{date:%Y}} is a str.format escape -> literal braces, NOT a date field
        node = self.NODE()
        result = node._format("{{date:%Y}}", 1, {"a": 0}, now=self.NOW)
        assert result == "{date:%Y}"

    def test_date_unknown_field_after_expansion_returns_template(self):
        # {date} expands fine, but {b} is unknown to str.format -> the whole
        # template is returned unchanged (after date expansion the {b} still
        # raises, so the original template is returned per the never-raise rule).
        node = self.NODE()
        result = node._format("{date:%Y} {b}", 1, {"a": 0}, now=self.NOW)
        assert result == "{date:%Y} {b}"

    def test_date_bad_strftime_returns_template_unchanged(self):
        # When strftime itself raises (e.g. platform-specific failure), the
        # placeholder is left verbatim by the date pass. But that leftover
        # "{date:%Y-%m-%d}" is then re-interpreted by str.format as a reference
        # to field "date" (which we don't supply) -> KeyError -> the whole
        # template is returned unchanged, per the never-raise contract.
        # We force the raise deterministically via a stub whose strftime raises
        # (invalid directives like %Q are platform-dependent: on macOS they
        # render as "Q" rather than raising).
        class FailingClock:
            def strftime(self, fmt):  # noqa: ANN001, ANN202
                raise ValueError("simulated strftime failure")

        node = self.NODE()
        result = node._format("{date:%Y-%m-%d} {a}", 1, {"a": 7}, now=FailingClock())
        assert result == "{date:%Y-%m-%d} {a}"


class TestCSimpleShowTextList:
    NODE = CSimpleShowTextList

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("STRING",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("text",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "show"

    def test_is_output_node(self):
        # ComfyUI only keeps side-effect leaf nodes whose OUTPUT_NODE is True;
        # this node displays text (a leaf) so it MUST be one or it gets pruned
        # from the execution graph when nothing consumes its output.
        assert self.NODE.OUTPUT_NODE is True

    def test_input_is_list_true(self):
        # Critical: without this ComfyUI iterates per-item and calls show() once
        # per wired STRING, so we'd never see the whole list at once. With it,
        # every wired STRING arrives as a single Python list in one call.
        assert self.NODE.INPUT_IS_LIST is True

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert "text" in required
        assert required["text"][0] == "STRING"
        # forceInput: the slot is wiring-only, no editable text widget on it.
        assert required["text"][1].get("forceInput") is True

    # -- behaviour: merging -------------------------------------------------
    def test_merge_single_text(self):
        node = self.NODE()
        assert node._merge(["hello"]) == "hello"

    def test_merge_multiple_texts_with_newlines(self):
        node = self.NODE()
        result = node._merge(["line1", "line2", "line3"])
        assert result == "line1\nline2\nline3"

    def test_merge_preserves_text_that_already_contains_newlines(self):
        # an item may itself be multi-line; newlines inside items are preserved
        node = self.NODE()
        result = node._merge(["a\nb", "c"])
        assert result == "a\nb\nc"

    def test_merge_empty_list(self):
        node = self.NODE()
        assert node._merge([]) == ""

    def test_merge_all_empty_strings(self):
        node = self.NODE()
        # three empty strings joined by newlines -> two newlines, three lines
        result = node._merge(["", "", ""])
        assert result == "\n\n"

    def test_merge_drops_none_entries(self):
        node = self.NODE()
        result = node._merge(["a", None, "b"])
        assert result == "a\nb"

    def test_merge_coerces_non_string_items(self):
        # wired non-STRING types (e.g. an INT that slipped through) must not crash
        node = self.NODE()
        result = node._merge(["count", 42, 3.14])
        assert result == "count\n42\n3.14"

    def test_merge_scalar_input_is_wrapped(self):
        # defensive: if ComfyUI ever hands a bare scalar instead of a list
        node = self.NODE()
        assert node._merge("just a string") == "just a string"
        assert node._merge(7) == "7"

    def test_merge_none_input(self):
        node = self.NODE()
        assert node._merge(None) == ""

    # -- behaviour: show() return shape -------------------------------------
    def test_show_returns_result_and_ui(self):
        out = self.NODE().show(["a", "b"])
        # ui.text carries the full merged multi-line string (the frontend
        # extension renders it verbatim into a read-only text block).
        assert out["ui"]["text"] == "a\nb"
        # result carries the merged string onto the output port
        assert out["result"] == ("a\nb",)

    def test_show_result_is_a_tuple_matching_return_types(self):
        out = self.NODE().show(["x"])
        result = out["result"]
        assert isinstance(result, tuple)
        assert len(result) == 1  # matches RETURN_TYPES = ("STRING",)

    def test_show_empty_input(self):
        out = self.NODE().show([])
        assert out["result"] == ("",)
        assert out["ui"]["text"] == ""

    def test_show_preserves_multiline_items_in_ui(self):
        # a multi-line item keeps its internal newline in ui.text
        out = self.NODE().show(["a\nb", "c"])
        assert out["ui"]["text"] == "a\nb\nc"
        assert out["result"] == ("a\nb\nc",)

    def test_show_never_raises(self):
        node = self.NODE()
        for text in [None, [None], ["a", None, 1, {"k": "v"}], "scalar", 0]:
            out = node.show(text)
            assert isinstance(out, dict)
            assert "result" in out and "ui" in out
