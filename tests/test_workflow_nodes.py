"""Tests for the workflow / utility nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* Directory image counting behaviour of CSimpleDirectoryImageCount.
* Directory file clearing behaviour of CSimpleDirectoryClean.
* Parameter validation / robustness for bad paths.
"""

import os

from csimpletools_nodes.workflow_nodes import CSimpleDirectoryClean, CSimpleDirectoryImageCount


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
