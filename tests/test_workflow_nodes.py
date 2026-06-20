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

import pytest

from csimpletools_nodes.workflow_nodes import (
    CSimpleAnyPassthrough,
    CSimpleDirectoryClean,
    CSimpleDirectoryImageCount,
    CSimpleFirstExistingDirectory,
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
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"directory1", "directory2", "directory3", "directory4", "directory5"} <= set(required)
        for slot in ("directory1", "directory2", "directory3", "directory4", "directory5"):
            assert required[slot][0] == "STRING"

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
        required = input_types["required"]
        optional = input_types["optional"]
        # value is the required passthrough input, wildcard type
        assert required["value"] == ("*",)
        # dependencies are optional topology pins, wildcard type
        assert {"dependency1", "dependency2", "dependency3", "dependency4", "dependency5"} <= set(optional)
        for slot in ("dependency1", "dependency2", "dependency3", "dependency4", "dependency5"):
            assert optional[slot] == ("*",)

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
