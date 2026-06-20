"""Tests for the image processing nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* INPUT_IS_LIST semantics of CSimpleImageListSize (the whole list is counted,
  not one per item).
* Saving behaviour of CSimpleImageListSave (files written, naming, count).
* Robustness for edge-case inputs.
"""

import pytest
import torch

from csimpletools_nodes.image_nodes import CSimpleImageListSave, CSimpleImageListSize


class TestCSimpleImageListSize:
    NODE = CSimpleImageListSize

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("INT",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("size",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "size"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert "images" in required
        assert required["images"] == ("IMAGE",)

    def test_input_is_list_true(self):
        # Critical: without this ComfyUI iterates per-item and reports 1 N times
        # instead of counting the whole list (e.g. five 1s instead of 5).
        assert self.NODE.INPUT_IS_LIST is True

    # -- behaviour (list input — the real ComfyUI shape) --------------------
    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def test_size_empty_list(self):
        # ComfyUI passes a Python list of image tensors when INPUT_IS_LIST is set
        (result,) = self.NODE().size([])
        assert result == 0

    def test_size_single_item_list(self):
        (result,) = self.NODE().size([self._img()])
        assert result == 1

    def test_size_five_item_list(self):
        # regression for the reported bug: 5 wired images must report 5,
        # not five separate 1s
        images = [self._img() for _ in range(5)]
        (result,) = self.NODE().size(images)
        assert result == 5

    @pytest.mark.parametrize("n", [1, 2, 3, 5, 8, 16])
    def test_size_various_list_lengths(self, n):
        images = [self._img() for _ in range(n)]
        (result,) = self.NODE().size(images)
        assert result == n

    def test_size_list_with_batched_tensors(self):
        # each list item may itself be a multi-image batch; size counts items
        images = [self._img(batch=3), self._img(batch=2)]
        (result,) = self.NODE().size(images)
        assert result == 2

    # -- fallback (single tensor) -------------------------------------------
    def test_size_single_tensor_fallback(self):
        # if ComfyUI ever hands a plain [B,H,W,C] tensor, fall back to B
        (result,) = self.NODE().size(self._img(batch=7))
        assert result == 7

    def test_size_single_image_tensor(self, sample_image_tensor):
        (result,) = self.NODE().size(sample_image_tensor)
        assert result == 1

    def test_size_empty_tensor_returns_zero(self):
        images = torch.zeros(0, 4, 4, 3, dtype=torch.float32)
        (result,) = self.NODE().size(images)
        assert result == 0

    # -- robustness ---------------------------------------------------------
    def test_size_none_input_returns_zero(self):
        (result,) = self.NODE().size(None)
        assert result == 0

    def test_size_non_tensor_returns_zero(self):
        (result,) = self.NODE().size("not a tensor")
        assert result == 0

    def test_size_helper_returns_int(self):
        value = self.NODE()._list_size([self._img()])
        assert isinstance(value, int)
        assert value == 1

    def test_size_returns_tuple(self):
        result = self.NODE().size([self._img()])
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleImageListSave:
    NODE = CSimpleImageListSave

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("INT",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("count",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "save"

    def test_input_is_list_true(self):
        assert self.NODE.INPUT_IS_LIST is True

    def test_is_output_node(self):
        # side-effect node: must always stay in the execution graph
        assert self.NODE.OUTPUT_NODE is True

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"images", "directory", "filename_prefix"} <= set(required)
        assert required["images"] == ("IMAGE",)
        assert required["directory"][0] == "STRING"
        assert required["filename_prefix"][0] == "STRING"

    def test_is_changed_forces_rerun(self):
        import math

        value = self.NODE.IS_CHANGED([self._img()], "/some/dir", "prefix")
        assert isinstance(value, float)
        assert math.isnan(value)
        assert value != value  # NaN != NaN: cache-invalidation contract

    # -- helpers ------------------------------------------------------------
    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def _list_pngs(self, directory):
        import os

        return sorted(os.listdir(directory))

    # -- behaviour ----------------------------------------------------------
    def test_save_writes_all_images_with_prefix_and_index(self, tmp_path):
        images = [self._img(), self._img(), self._img()]  # 3 images
        (count,) = self.NODE().save(images, str(tmp_path), "frame")
        assert count == 3
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png", "frame_0003.png"]

    def test_save_handles_batched_tensors_in_list(self, tmp_path):
        # each list item may be a batched tensor [B,H,W,C]; all frames are saved
        images = [self._img(batch=2), self._img(batch=1)]  # 3 frames total
        (count,) = self.NODE().save(images, str(tmp_path), "x")
        assert count == 3
        assert self._list_pngs(tmp_path) == ["x_0001.png", "x_0002.png", "x_0003.png"]

    def test_save_creates_missing_directory(self, tmp_path):
        target = tmp_path / "sub" / "deep" / "dir"
        (count,) = self.NODE().save([self._img()], str(target), "img")
        assert count == 1
        assert target.is_dir()
        assert self._list_pngs(target) == ["img_0001.png"]

    def test_save_empty_list_returns_zero(self, tmp_path):
        (count,) = self.NODE().save([], str(tmp_path), "img")
        assert count == 0
        assert self._list_pngs(tmp_path) == []

    def test_save_empty_directory_string_returns_zero(self, tmp_path):
        (count,) = self.NODE().save([self._img()], "", "img")
        assert count == 0

    def test_save_written_files_are_valid_pngs(self, tmp_path):
        from PIL import Image as PILImage

        # non-trivial content (a red-ish single pixel block) round-trips as a PNG
        red = torch.zeros(2, 2, 3, dtype=torch.float32)
        red[..., 0] = 1.0  # red channel full
        (count,) = self.NODE().save([red], str(tmp_path), "red")
        assert count == 1
        path = tmp_path / "red_0001.png"
        loaded = PILImage.open(path)
        loaded.load()
        assert loaded.size == (2, 2)

    def test_save_index_starts_at_one_and_is_zero_padded(self, tmp_path):
        (count,) = self.NODE().save([self._img()], str(tmp_path), "p")
        assert count == 1
        # single image -> index 1, zero-padded to 4 digits
        assert (tmp_path / "p_0001.png").exists()

    def test_save_returns_tuple(self, tmp_path):
        result = self.NODE().save([self._img()], str(tmp_path), "img")
        assert isinstance(result, tuple)
        assert len(result) == 1

    def test_save_overwrites_existing_files_on_rerun(self, tmp_path):
        # first run writes 2 files
        self.NODE().save([self._img(), self._img()], str(tmp_path), "frame")
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png"]
        # second run with 3 images should leave exactly 3 files (no stale leftovers from this run)
        # NOTE: stale files from a previous larger run are NOT auto-removed (documented behaviour)
        (count,) = self.NODE().save(
            [self._img(), self._img(), self._img()],
            str(tmp_path),
            "frame",
        )
        assert count == 3
        names = self._list_pngs(tmp_path)
        assert "frame_0003.png" in names
