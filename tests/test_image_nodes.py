"""Tests for the image processing nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* List-size reporting of CSimpleImageListSize.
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

    # -- behaviour ----------------------------------------------------------
    def test_size_single_image(self, sample_image_tensor):
        # sample_image_tensor fixture is batch=1
        (result,) = self.NODE().size(sample_image_tensor)
        assert result == 1

    def test_size_batched_images(self, sample_image_batch):
        # sample_image_batch fixture is batch=2
        (result,) = self.NODE().size(sample_image_batch)
        assert result == 2

    @pytest.mark.parametrize("batch", [1, 2, 3, 5, 8, 16])
    def test_size_various_batch_sizes(self, batch):
        images = torch.zeros(batch, 4, 4, 3, dtype=torch.float32)
        (result,) = self.NODE().size(images)
        assert result == batch

    def test_size_helper_returns_int(self, sample_image_tensor):
        value = self.NODE()._list_size(sample_image_tensor)
        assert isinstance(value, int)
        assert value == 1

    def test_size_none_input_returns_zero(self):
        # robustness: a missing/None image should not crash the workflow
        (result,) = self.NODE().size(None)
        assert result == 0

    def test_size_empty_tensor_returns_zero(self):
        # an empty batch dimension -> list size 0
        images = torch.zeros(0, 4, 4, 3, dtype=torch.float32)
        (result,) = self.NODE().size(images)
        assert result == 0

    def test_size_non_tensor_returns_zero(self):
        (result,) = self.NODE().size("not a tensor")
        assert result == 0

    def test_size_returns_tuple(self, sample_image_tensor):
        result = self.NODE().size(sample_image_tensor)
        assert isinstance(result, tuple)
        assert len(result) == 1
