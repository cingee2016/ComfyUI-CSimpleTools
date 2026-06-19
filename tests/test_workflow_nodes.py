"""Tests for the workflow / utility nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* Directory image counting behaviour of CSimpleDirectoryImageCount.
* Parameter validation / robustness for bad paths.
"""

from csimpletools_nodes.workflow_nodes import CSimpleDirectoryImageCount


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
