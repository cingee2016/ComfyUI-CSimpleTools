"""Tests for the image processing nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* INPUT_IS_LIST semantics of CSimpleImageListSize (the whole list is counted,
  not one per item).
* Robustness for edge-case inputs.
"""

import pytest
import torch

from csimpletools_nodes.image_nodes import CSimpleImageListSize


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
