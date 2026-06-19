"""Tests for the workflow / utility nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* Pass-through behaviour of CSimpleBatchProcess.
* Real branch-selection behaviour of CSimpleConditionRoute.
* Directory image counting behaviour of CSimpleDirectoryImageCount.
* Parameter validation.
"""

import pytest

from nodes.workflow_nodes import CSimpleBatchProcess, CSimpleConditionRoute, CSimpleDirectoryImageCount


class TestCSimpleBatchProcess:
    NODE = CSimpleBatchProcess

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("*",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "process"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"input", "batch_size"} <= set(required)
        assert required["input"] == ("*",)
        assert required["batch_size"][1]["default"] == 1

    # -- behaviour ----------------------------------------------------------
    def test_process_passthrough_with_tensor(self, sample_image_tensor):
        node = self.NODE()
        (result,) = node.process(sample_image_tensor, batch_size=4)
        assert result is sample_image_tensor

    def test_process_passthrough_with_scalar(self):
        node = self.NODE()
        (result,) = node.process(42, batch_size=2)
        assert result == 42

    @pytest.mark.parametrize("batch_size", [1, 8, 64])
    def test_process_various_batch_sizes(self, sample_image_batch, batch_size):
        node = self.NODE()
        (result,) = node.process(sample_image_batch, batch_size=batch_size)
        assert result is sample_image_batch

    def test_process_rejects_non_positive(self):
        node = self.NODE()
        with pytest.raises(ValueError, match="batch_size"):
            node.process("anything", batch_size=0)

    def test_process_returns_tuple(self):
        result = self.NODE().process(1, batch_size=1)
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleConditionRoute:
    NODE = CSimpleConditionRoute

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("*",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "route"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"condition", "on_true", "on_false"} <= set(required)
        assert required["condition"][0] == "BOOLEAN"
        assert required["on_true"] == ("*",)
        assert required["on_false"] == ("*",)

    # -- behaviour ----------------------------------------------------------
    def test_route_selects_on_true(self):
        node = self.NODE()
        (result,) = node.route(condition=True, on_true="yes", on_false="no")
        assert result == "yes"

    def test_route_selects_on_false(self):
        node = self.NODE()
        (result,) = node.route(condition=False, on_true="yes", on_false="no")
        assert result == "no"

    def test_route_truthy_values(self):
        node = self.NODE()
        for truthy in [True, 1, "non-empty", [0]]:
            (result,) = node.route(condition=truthy, on_true="T", on_false="F")
            assert result == "T"

    def test_route_falsy_values(self):
        node = self.NODE()
        for falsy in [False, 0, "", []]:
            (result,) = node.route(condition=falsy, on_true="T", on_false="F")
            assert result == "F"

    def test_route_with_tensors(self, sample_image_tensor, sample_image_batch):
        node = self.NODE()
        (result,) = node.route(condition=True, on_true=sample_image_tensor, on_false=sample_image_batch)
        assert result is sample_image_tensor

        (result,) = node.route(condition=False, on_true=sample_image_tensor, on_false=sample_image_batch)
        assert result is sample_image_batch

    def test_route_returns_tuple(self):
        result = self.NODE().route(True, 1, 2)
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleDirectoryImageCount:
    NODE = CSimpleDirectoryImageCount
    IMAGE_EXTS = [".jpg", ".jpeg", ".png", ".webp"]

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/workflow"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("INT",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("count",)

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
        (result,) = self.NODE().count(str(tmp_path))
        assert result == 4

    def test_count_case_insensitive(self, tmp_path):
        self._make_images(tmp_path, ["A.JPG", "B.Png", "C.WebP"])
        (result,) = self.NODE().count(str(tmp_path))
        assert result == 3

    def test_count_empty_directory(self, tmp_path):
        (result,) = self.NODE().count(str(tmp_path))
        assert result == 0

    def test_count_ignores_non_image_files(self, tmp_path):
        self._make_images(tmp_path, ["readme.txt", "data.json", "notes.md"])
        (result,) = self.NODE().count(str(tmp_path))
        assert result == 0

    def test_count_nonexistent_directory_returns_zero(self):
        (result,) = self.NODE().count("/definitely/does/not/exist/xyz123")
        assert result == 0

    def test_count_empty_string_returns_zero(self):
        (result,) = self.NODE().count("")
        assert result == 0

    def test_count_file_path_returns_zero(self, tmp_path):
        # a path that exists but is a file, not a directory
        file_path = tmp_path / "not_a_dir.jpg"
        file_path.write_bytes(b"")
        (result,) = self.NODE().count(str(file_path))
        assert result == 0

    def test_count_non_recursive(self, tmp_path):
        # images in the top dir should be counted...
        self._make_images(tmp_path, ["top.png"])
        # ...but images in a nested subdir should NOT.
        sub = tmp_path / "sub"
        sub.mkdir()
        self._make_images(sub, ["nested.png", "nested.jpg"])
        (result,) = self.NODE().count(str(tmp_path))
        assert result == 1

    def test_count_returns_tuple(self, tmp_path):
        result = self.NODE().count(str(tmp_path))
        assert isinstance(result, tuple)
        assert len(result) == 1
