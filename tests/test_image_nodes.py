"""Tests for the image processing nodes.

Focuses on:
* Node contract structure (CATEGORY, RETURN_TYPES, FUNCTION, INPUT_TYPES).
* Pass-through behaviour of the stub implementations.
* Validation of user-supplied parameters.
"""

import pytest

from nodes.image_nodes import CSimpleImageFilter, CSimpleImageResize


class TestCSimpleImageResize:
    NODE = CSimpleImageResize

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("IMAGE",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("IMAGE",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "resize"

    def test_input_types_structure(self):
        input_types = self.NODE.INPUT_TYPES()
        assert "required" in input_types
        required = input_types["required"]
        # all expected keys present
        assert {"image", "width", "height", "method"} <= set(required)
        # image input is the IMAGE type
        assert required["image"] == ("IMAGE",)
        # method is a fixed list of options
        method_spec = required["method"]
        assert method_spec[0] == ["nearest-exact", "bilinear", "bicubic", "area"]
        assert method_spec[1]["default"] == "bilinear"

    def test_input_types_width_height_bounds(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert required["width"][1]["min"] == 1
        assert required["height"][1]["min"] == 1

    # -- behaviour ----------------------------------------------------------
    def test_resize_passthrough(self, sample_image_tensor):
        node = self.NODE()
        (result,) = node.resize(sample_image_tensor, width=64, height=64, method="bilinear")
        # stub returns the same tensor object
        assert result is sample_image_tensor

    @pytest.mark.parametrize("method", ["nearest-exact", "bilinear", "bicubic", "area"])
    def test_resize_all_methods(self, sample_image_tensor, method):
        node = self.NODE()
        (result,) = node.resize(sample_image_tensor, width=32, height=32, method=method)
        assert result is sample_image_tensor

    @pytest.mark.parametrize("width,height", [(1, 1), (256, 256), (8192, 8192)])
    def test_resize_various_sizes(self, sample_image_tensor, width, height):
        node = self.NODE()
        (result,) = node.resize(sample_image_tensor, width=width, height=height, method="bilinear")
        assert result is sample_image_tensor

    def test_resize_rejects_non_positive(self, sample_image_tensor):
        node = self.NODE()
        with pytest.raises(ValueError, match="width and height"):
            node.resize(sample_image_tensor, width=0, height=64, method="bilinear")

    def test_resize_returns_tuple(self, sample_image_tensor):
        # ComfyUI expects FUNCTION to return a tuple matching RETURN_TYPES length.
        result = self.NODE().resize(sample_image_tensor, 32, 32, "bilinear")
        assert isinstance(result, tuple)
        assert len(result) == 1


class TestCSimpleImageFilter:
    NODE = CSimpleImageFilter

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("IMAGE",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "apply_filter"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"image", "filter_type", "strength"} <= set(required)
        assert required["image"] == ("IMAGE",)
        assert required["filter_type"][0] == ["none", "blur", "sharpen", "grayscale", "invert"]
        assert required["strength"][1]["default"] == 1.0

    # -- behaviour ----------------------------------------------------------
    @pytest.mark.parametrize("filter_type", ["none", "blur", "sharpen", "grayscale", "invert"])
    def test_filter_passthrough(self, sample_image_tensor, filter_type):
        node = self.NODE()
        (result,) = node.apply_filter(sample_image_tensor, filter_type=filter_type, strength=0.5)
        assert result is sample_image_tensor

    @pytest.mark.parametrize("strength", [0.0, 0.5, 1.0])
    def test_filter_strength_range(self, sample_image_tensor, strength):
        node = self.NODE()
        (result,) = node.apply_filter(sample_image_tensor, "blur", strength=strength)
        assert result is sample_image_tensor

    def test_filter_returns_tuple(self, sample_image_tensor):
        result = self.NODE().apply_filter(sample_image_tensor, "none", 1.0)
        assert isinstance(result, tuple)
        assert len(result) == 1
