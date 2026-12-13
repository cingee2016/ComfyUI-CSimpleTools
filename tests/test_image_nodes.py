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

from csimpletools_nodes.image_nodes import (
    CSimpleImageListLoad,
    CSimpleImageListSave,
    CSimpleImageListSize,
    CSimpleImageListUnpack,
    CSimpleImageSave,
    _build_filename,
    _build_stem,
    _build_unindexed_filename,
    _next_unique_path,
    _split_frames,
)
from csimpletools_nodes.utils import ImagePath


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


class TestCSimpleImageListUnpack:
    NODE = CSimpleImageListUnpack

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("IMAGE",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("images",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "relist"

    def test_output_is_list(self):
        # the picked item is emitted as a list, so downstream list-aware nodes
        # see its elements one by one
        assert self.NODE.OUTPUT_IS_LIST == (True,)

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert required["images"] == ("IMAGE",)
        assert required["unpack"][0] == "INT"
        assert required["unpack"][1] == {"default": 0}

    # -- helpers ------------------------------------------------------------
    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def _images(self, n=3):
        return [self._img() for _ in range(n)]

    # -- behaviour ----------------------------------------------------------
    def test_picks_index_wrapped_in_list(self):
        # in ComfyUI every input of an INPUT_IS_LIST node arrives as a 1-element list
        images = self._images()
        (result,) = self.NODE().relist(images, [1])
        assert result is images[1]

    def test_picks_plain_scalar_index(self):
        # a plain number is accepted too (direct calls / unit tests)
        images = self._images()
        (result,) = self.NODE().relist(images, 1)
        assert result is images[1]

    def test_picks_first_and_last(self):
        images = self._images()
        node = self.NODE()
        assert node._relist(images, [0]) is images[0]
        assert node._relist(images, [2]) is images[2]

    def test_picks_an_item_that_is_itself_a_list(self):
        # the CSimpleImageListPack shape: each item is a group (image list)
        groups = [[self._img(), self._img()], [self._img()], [self._img(), self._img()]]
        (result,) = self.NODE().relist(groups, [2])
        assert result is groups[2]
        assert len(result) == 2

    def test_index_equal_to_size_returns_empty(self):
        images = self._images()
        (result,) = self.NODE().relist(images, [3])
        assert result == []

    def test_index_beyond_size_returns_empty(self):
        images = self._images()
        assert self.NODE()._relist(images, [99]) == []

    def test_negative_index_returns_empty(self):
        images = self._images()
        node = self.NODE()
        # -1 must not wrap around to the last item
        assert node._relist(images, [-1]) == []
        assert node._relist(images, -3) == []

    def test_empty_image_list_returns_empty(self):
        assert self.NODE()._relist([], [0]) == []

    def test_relist_returns_tuple(self):
        result = self.NODE().relist(self._images(1), [0])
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
        expected = {
            "images",
            "directory",
            "filename_prefix",
            "filename_suffix",
            "clean_before_save",
            "use_index",
            "overwrite",
        }
        required = self.NODE.INPUT_TYPES()["required"]
        assert expected <= set(required)
        assert required["images"] == ("IMAGE",)
        assert required["directory"][0] == "STRING"
        assert required["filename_prefix"][0] == "STRING"
        assert required["filename_suffix"][0] == "STRING"
        assert required["clean_before_save"][0] == "BOOLEAN"
        assert required["use_index"] == ("BOOLEAN", {"default": True})
        assert required["overwrite"] == ("BOOLEAN", {"default": False})

    def test_use_index_and_overwrite_are_the_last_inputs(self):
        # 新 widget 必须排在最后：ComfyUI 按 widget 顺序存取工作流里的值，
        # 插到中间会让旧工作流的 clean_before_save 错位。
        required = self.NODE.INPUT_TYPES()["required"]
        assert list(required)[-2:] == ["use_index", "overwrite"]

    def test_is_changed_forces_rerun(self):
        import math

        value = self.NODE.IS_CHANGED([self._img()], "/some/dir", "prefix", "", True)
        assert isinstance(value, float)
        assert math.isnan(value)
        assert value != value  # NaN != NaN: cache-invalidation contract

    # -- helpers ------------------------------------------------------------
    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def _list_pngs(self, directory):
        import os

        return sorted(f for f in os.listdir(directory) if f.endswith(".png"))

    # -- behaviour ----------------------------------------------------------
    def test_save_writes_all_images_with_prefix_and_index(self, tmp_path):
        images = [self._img(), self._img(), self._img()]  # 3 images
        (count,) = self.NODE().save(images, str(tmp_path), "frame", "", False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png", "frame_0003.png"]

    def test_save_with_suffix_appends_suffix(self, tmp_path):
        images = [self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), "frame", "final", False)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["frame_0001_final.png", "frame_0002_final.png"]

    def test_save_with_empty_suffix_no_trailing_underscore(self, tmp_path):
        # empty suffix -> no trailing underscore (regression for naming)
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img_0001.png"]

    def test_save_handles_batched_tensors_in_list(self, tmp_path):
        # each list item may be a batched tensor [B,H,W,C]; all frames are saved
        images = [self._img(batch=2), self._img(batch=1)]  # 3 frames total
        (count,) = self.NODE().save(images, str(tmp_path), "x", "", False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["x_0001.png", "x_0002.png", "x_0003.png"]

    def test_save_creates_missing_directory(self, tmp_path):
        target = tmp_path / "sub" / "deep" / "dir"
        (count,) = self.NODE().save([self._img()], str(target), "img", "", False)
        assert count == 1
        assert target.is_dir()
        assert self._list_pngs(target) == ["img_0001.png"]

    def test_save_empty_list_returns_zero(self, tmp_path):
        (count,) = self.NODE().save([], str(tmp_path), "img", "", False)
        assert count == 0
        assert self._list_pngs(tmp_path) == []

    def test_save_empty_directory_string_returns_zero(self, tmp_path):
        (count,) = self.NODE().save([self._img()], "", "img", "", False)
        assert count == 0

    def test_save_written_files_are_valid_pngs(self, tmp_path):
        from PIL import Image as PILImage

        # non-trivial content (a red-ish single pixel block) round-trips as a PNG
        red = torch.zeros(2, 2, 3, dtype=torch.float32)
        red[..., 0] = 1.0  # red channel full
        (count,) = self.NODE().save([red], str(tmp_path), "red", "", False)
        assert count == 1
        path = tmp_path / "red_0001.png"
        loaded = PILImage.open(path)
        loaded.load()
        assert loaded.size == (2, 2)

    def test_save_rgba_image_keeps_alpha(self, tmp_path):
        from PIL import Image as PILImage

        # 两个像素的 alpha 不同，写死 RGB 模式会按字节错位解码
        rgba = torch.zeros(1, 1, 2, 4, dtype=torch.float32)
        rgba[0, 0, 0] = torch.tensor([1.0, 0.0, 0.0, 1.0])
        rgba[0, 0, 1] = torch.tensor([0.0, 1.0, 0.0, 0.5])
        (count,) = self.NODE().save([rgba], str(tmp_path), "img", "", False)
        assert count == 1
        loaded = PILImage.open(tmp_path / "img_0001.png")
        assert loaded.mode == "RGBA"
        assert loaded.getpixel((0, 0)) == (255, 0, 0, 255)
        assert loaded.getpixel((1, 0)) == (0, 255, 0, 128)

    def test_save_grayscale_image_keeps_single_channel(self, tmp_path):
        from PIL import Image as PILImage

        gray = torch.full((1, 2, 2, 1), 0.5, dtype=torch.float32)
        (count,) = self.NODE().save([gray], str(tmp_path), "img", "", False)
        assert count == 1
        loaded = PILImage.open(tmp_path / "img_0001.png")
        assert loaded.mode == "L"
        assert loaded.getpixel((0, 0)) == 128

    def test_save_suffix_list_matches_each_image(self, tmp_path):
        # 多个 STRING 输出接到 filename_suffix 时它是一个列表：第 i 张图用第 i 个后缀
        images = [self._img(), self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), "x", ["a", "b", "c"], False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["x_0001_a.png", "x_0002_b.png", "x_0003_c.png"]

    def test_save_single_suffix_list_applies_to_all_images(self, tmp_path):
        # 只有一个元素时所有图片共用，与原来一致
        (count,) = self.NODE().save([self._img(), self._img()], str(tmp_path), "x", ["final"], False)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["x_0001_final.png", "x_0002_final.png"]

    def test_save_suffix_list_shorter_than_images_uses_empty_suffix(self, tmp_path):
        images = [self._img(), self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), "x", ["a", "b"], False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["x_0001_a.png", "x_0002_b.png", "x_0003.png"]

    def test_save_suffix_follows_list_item_not_frame(self, tmp_path):
        # 批量张量算一项，其中的每帧共用同一个后缀
        images = [self._img(batch=2), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), "x", ["p", "q"], False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["x_0001_p.png", "x_0002_p.png", "x_0003_q.png"]

    def test_save_prefix_list_matches_each_image(self, tmp_path):
        images = [self._img(), self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), ["a", "b", "c"], "", False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["a_0001.png", "b_0002.png", "c_0003.png"]

    def test_save_prefix_and_suffix_lists_combined(self, tmp_path):
        # 前缀和后缀都是列表时，同一次保存里两者按各自的序号对应
        images = [self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), ["a", "b"], ["x", "y"], False)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["a_0001_x.png", "b_0002_y.png"]

    def test_save_index_starts_at_one_and_is_zero_padded(self, tmp_path):
        (count,) = self.NODE().save([self._img()], str(tmp_path), "p", "", False)
        assert count == 1
        # single image -> index 1, zero-padded to 4 digits
        assert (tmp_path / "p_0001.png").exists()

    def test_save_returns_tuple(self, tmp_path):
        result = self.NODE().save([self._img()], str(tmp_path), "img", "", False)
        assert isinstance(result, tuple)
        assert len(result) == 1

    def test_save_without_clean_leaves_stale_files(self, tmp_path):
        # default behaviour (clean=False): existing files are never overwritten;
        # new images are saved with incremented indices to avoid conflicts
        self.NODE().save([self._img(), self._img()], str(tmp_path), "frame", "", False)
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png"]
        # second run with 1 image -> frame_0001 and frame_0002 already exist,
        # so the new image is saved as frame_0003
        (count,) = self.NODE().save([self._img()], str(tmp_path), "frame", "", False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png", "frame_0003.png"]

    # -- use_index ----------------------------------------------------------
    def test_save_without_index_drops_index_from_filename(self, tmp_path):
        # use_index 关闭：文件名不带序号
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False, False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img.png"]

    def test_save_without_index_keeps_suffix(self, tmp_path):
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "final", False, False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img_final.png"]

    def test_save_without_index_prefix_list_keeps_distinct_names(self, tmp_path):
        # 每项各有前缀时不需要序号：直接得到 a.png / b.png / c.png
        images = [self._img(), self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), ["a", "b", "c"], "", False, False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["a.png", "b.png", "c.png"]

    def test_save_with_index_leaves_unindexed_file_alone(self, tmp_path):
        # 默认开启序号时行为不变：img.png 已存在也不受影响，仍存为 img_0001.png
        (tmp_path / "img.png").write_bytes(b"")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img.png", "img_0001.png"]

    # -- overwrite ----------------------------------------------------------
    def test_save_without_index_appends_index_when_file_exists(self, tmp_path):
        # 不覆盖 + 不带序号：img.png 已存在，则在整个文件名最后加 4 位序号，原文件保留
        (tmp_path / "img.png").write_bytes(b"old")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False, False, False)
        assert count == 1
        assert (tmp_path / "img.png").read_bytes() == b"old"
        assert self._list_pngs(tmp_path) == ["img.png", "img_0001.png"]

    def test_save_without_index_appends_index_after_suffix(self, tmp_path):
        # 序号加在整个文件名最后，即 suffix 之后：img_final_0001.png
        (tmp_path / "img_final.png").write_bytes(b"")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "final", False, False, False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img_final.png", "img_final_0001.png"]

    def test_save_without_index_appended_index_skips_taken(self, tmp_path):
        (tmp_path / "img.png").write_bytes(b"")
        (tmp_path / "img_0001.png").write_bytes(b"")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False, False, False)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img.png", "img_0001.png", "img_0002.png"]

    def test_save_without_index_same_name_images_get_sequential_names(self, tmp_path):
        # 同一批里同名的图依次得到 img.png / img_0001.png / img_0002.png，互不覆盖
        images = [self._img(), self._img(), self._img()]
        (count,) = self.NODE().save(images, str(tmp_path), "img", "", False, False, False)
        assert count == 3
        assert self._list_pngs(tmp_path) == ["img.png", "img_0001.png", "img_0002.png"]

    def test_overwrite_without_index_replaces_existing_file(self, tmp_path):
        # overwrite 打开：img.png 已存在则直接覆盖
        stale = tmp_path / "img.png"
        stale.write_bytes(b"stale")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False, False, True)
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img.png"]
        assert stale.read_bytes() != b"stale"

    def test_overwrite_without_index_same_name_images_overwrite_each_other(self, tmp_path):
        # 同一批里前缀/后缀相同的图会互相覆盖，只剩最后一张；count 仍按保存次数计
        (count,) = self.NODE().save([self._img(), self._img()], str(tmp_path), "img", "", False, False, True)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["img.png"]

    def test_overwrite_with_index_replaces_existing_file(self, tmp_path):
        # overwrite 打开：img_0001.png 已存在则覆盖它，而不是顺延到 img_0002.png
        stale = tmp_path / "img_0001.png"
        stale.write_bytes(b"stale")
        (count,) = self.NODE().save([self._img(), self._img()], str(tmp_path), "img", "", False, True, True)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["img_0001.png", "img_0002.png"]
        assert stale.read_bytes() != b"stale"

    def test_no_overwrite_with_index_keeps_incrementing(self, tmp_path):
        # overwrite 关闭（默认）：带序号时仍是原来的顺延行为
        (tmp_path / "img_0001.png").write_bytes(b"old")
        (count,) = self.NODE().save([self._img()], str(tmp_path), "img", "", False, True, False)
        assert count == 1
        assert (tmp_path / "img_0001.png").read_bytes() == b"old"
        assert self._list_pngs(tmp_path) == ["img_0001.png", "img_0002.png"]

    def test_save_accepts_list_wrapped_boolean_inputs(self, tmp_path):
        # INPUT_IS_LIST 下布尔输入以列表形式到达
        (tmp_path / "img.png").write_bytes(b"")
        (count,) = self.NODE().save([self._img()], [str(tmp_path)], ["img"], [""], [False], [False], [True])
        assert count == 1
        assert self._list_pngs(tmp_path) == ["img.png"]

    def test_target_path_overwrite_without_index_keeps_index(self, tmp_path):
        node = self.NODE()
        path, idx = node._target_path(str(tmp_path), "p", "final", False, True, 7)
        assert path == str(tmp_path / "p_final.png")
        assert idx == 7

    def test_target_path_overwrite_with_index_counts_up(self, tmp_path):
        (tmp_path / "p_0008_final.png").write_bytes(b"")
        node = self.NODE()
        path, idx = node._target_path(str(tmp_path), "p", "final", True, True, 7)
        # 已存在也照用，由调用方覆盖
        assert path == str(tmp_path / "p_0008_final.png")
        assert idx == 8

    def test_target_path_without_index_uses_unindexed_name_when_free(self, tmp_path):
        node = self.NODE()
        path, idx = node._target_path(str(tmp_path), "p", "final", False, False, 0)
        assert path == str(tmp_path / "p_final.png")
        assert idx == 0

    def test_target_path_without_index_appends_index_when_taken(self, tmp_path):
        (tmp_path / "p_final.png").write_bytes(b"")
        node = self.NODE()
        path, idx = node._target_path(str(tmp_path), "p", "final", False, False, 0)
        assert path == str(tmp_path / "p_final_0001.png")
        assert idx == 1

    def test_target_path_with_index_finds_next_free(self, tmp_path):
        (tmp_path / "p_0008_final.png").write_bytes(b"")
        node = self.NODE()
        path, idx = node._target_path(str(tmp_path), "p", "final", True, False, 7)
        assert path == str(tmp_path / "p_0009_final.png")
        assert idx == 9

    # -- clean_before_save --------------------------------------------------
    def test_clean_before_save_removes_stale_files(self, tmp_path):
        # pre-populate with files from a previous, larger run (incl. a stray prefix)
        self.NODE().save([self._img(), self._img(), self._img()], str(tmp_path), "frame", "", False)
        assert len(self._list_pngs(tmp_path)) == 3
        # now save only 1 image with clean_before_save=True
        (count,) = self.NODE().save([self._img()], str(tmp_path), "frame", "", True)
        assert count == 1
        # stale files gone; only the freshly-saved image remains
        assert self._list_pngs(tmp_path) == ["frame_0001.png"]

    def test_clean_before_save_preserves_subdirectories(self, tmp_path):
        # clean is non-recursive: a pre-existing subdir must survive
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "nested.png").write_bytes(b"")
        self.NODE().save([self._img()], str(tmp_path), "frame", "", True)
        assert self._list_pngs(tmp_path) == ["frame_0001.png"]
        assert (tmp_path / "sub" / "nested.png").exists()  # subdir untouched

    def test_clean_before_save_on_empty_directory(self, tmp_path):
        # clean on an already-empty dir is a no-op; save proceeds normally
        (count,) = self.NODE().save([self._img(), self._img()], str(tmp_path), "x", "", True)
        assert count == 2
        assert self._list_pngs(tmp_path) == ["x_0001.png", "x_0002.png"]

    def test_clean_before_save_no_directory_skipped(self, tmp_path):
        # empty directory string short-circuits before clean/save run
        (count,) = self.NODE().save([self._img()], "", "img", "", True)
        assert count == 0

    def test_clean_files_helper_is_safe_on_missing_dir(self):
        # _clean_files must not raise on a non-existent path
        node = self.NODE()
        node._clean_files("/definitely/does/not/exist/zzz")  # no exception

    # -- INPUT_IS_LIST scalar unwrapping ------------------------------------
    def test_unwrap_helper(self):
        node = self.NODE()
        # single-element list -> the scalar
        assert node._unwrap(["/a/path"]) == "/a/path"
        assert node._unwrap(["prefix"]) == "prefix"
        assert node._unwrap([True]) is True
        # scalar passes through unchanged
        assert node._unwrap("/a/path") == "/a/path"
        assert node._unwrap("prefix") == "prefix"
        assert node._unwrap(False) is False
        # empty list -> empty string (defensive)
        assert node._unwrap([]) == ""

    def test_save_accepts_list_wrapped_scalar_inputs(self, tmp_path):
        # THIS is what ComfyUI actually passes with INPUT_IS_LIST=True: every
        # input is a list. directory/filename_prefix/filename_suffix/clean arrive
        # as ["/path"], ["frame"], [""], [False]. Previously this raised TypeError
        # at os.makedirs(list). Now scalars are unwrapped.
        (count,) = self.NODE().save(
            [self._img(), self._img()],
            [str(tmp_path)],  # list-wrapped directory
            ["frame"],  # list-wrapped filename_prefix
            [""],  # list-wrapped filename_suffix
            [False],  # list-wrapped clean_before_save
        )
        assert count == 2
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png"]

    def test_save_list_wrapped_inputs_with_clean(self, tmp_path):
        # pre-populate, then save with list-wrapped inputs + clean_before_save=[True]
        self.NODE().save([self._img(), self._img(), self._img()], str(tmp_path), "frame", "", False)
        (count,) = self.NODE().save(
            [self._img()],
            [str(tmp_path)],
            ["frame"],
            [""],
            [True],
        )
        assert count == 1
        assert self._list_pngs(tmp_path) == ["frame_0001.png"]

    def test_save_list_wrapped_empty_directory_returns_zero(self, tmp_path):
        (count,) = self.NODE().save([self._img()], [""], [""], ["img"], [True])
        assert count == 0


class TestCSimpleImageListLoad:
    NODE = CSimpleImageListLoad

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("IMAGE",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("images",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "load"

    def test_output_is_list(self):
        # critical: unrolls the returned list so downstream list nodes see N images
        assert self.NODE.OUTPUT_IS_LIST == (True,)

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"directory", "include_subdirectories"} <= set(required)
        assert required["directory"][0] == "STRING"
        assert required["include_subdirectories"][0] == "BOOLEAN"

    def test_is_changed_forces_rerun(self):
        import math

        value = self.NODE.IS_CHANGED("/some/dir", False, 0, -1)
        assert isinstance(value, float)
        assert math.isnan(value)
        assert value != value  # NaN != NaN: cache-invalidation contract

    # -- helpers ------------------------------------------------------------
    def _write_png(self, path):
        from PIL import Image

        Image.new("RGB", (2, 2), (10, 20, 30)).save(path)

    def _load(self, directory, include_subdirectories=False, start=0, batch=-1):
        (images,) = self.NODE().load(directory, include_subdirectories, start, batch)
        return images  # a Python list of tensors (OUTPUT_IS_LIST unroll target)

    # -- enumeration: flat mode ---------------------------------------------
    def test_flat_loads_all_images_alphabetical(self, tmp_path):
        for name in ["c.png", "a.png", "b.png"]:
            self._write_png(tmp_path / name)
        images = self._load(str(tmp_path))
        # result has one tensor per image, in alphabetical order
        assert len(images) == 3
        # the *collection* of images returned matches the sorted filenames
        import os

        paths = ImagePath.collect_paths(str(tmp_path), False)
        assert [os.path.basename(p) for p in paths] == ["a.png", "b.png", "c.png"]

    def test_flat_case_insensitive_sort(self, tmp_path):
        for name in ["Banana.png", "apple.png", "Cherry.png"]:
            self._write_png(tmp_path / name)
        paths = ImagePath.collect_paths(str(tmp_path), False)
        import os

        assert [os.path.basename(p) for p in paths] == ["apple.png", "Banana.png", "Cherry.png"]

    def test_flat_ignores_non_image_files(self, tmp_path):
        self._write_png(tmp_path / "a.png")
        (tmp_path / "notes.txt").write_text("x")
        (tmp_path / "data.json").write_text("x")
        images = self._load(str(tmp_path))
        assert len(images) == 1

    def test_flat_ignores_subdirectories_by_default(self, tmp_path):
        self._write_png(tmp_path / "top.png")
        sub = tmp_path / "sub"
        sub.mkdir()
        self._write_png(sub / "nested.png")
        images = self._load(str(tmp_path), include_subdirectories=False)
        assert len(images) == 1  # only top.png, nested.png is skipped

    def test_flat_loads_various_extensions(self, tmp_path):
        from PIL import Image

        Image.new("RGB", (2, 2)).save(tmp_path / "a.jpg")
        Image.new("RGB", (2, 2)).save(tmp_path / "b.jpeg")
        Image.new("RGB", (2, 2)).save(tmp_path / "c.webp")
        Image.new("RGB", (2, 2)).save(tmp_path / "d.png")
        images = self._load(str(tmp_path))
        assert len(images) == 4

    # -- enumeration: recursive DFS mode ------------------------------------
    def test_dfs_emits_files_before_descending(self, tmp_path):
        # structure:
        #   root: top1.png, top2.png
        #   root/sub_a: a1.png
        #   root/sub_b: b1.png, b2.png
        self._write_png(tmp_path / "top1.png")
        self._write_png(tmp_path / "top2.png")
        sub_a = tmp_path / "sub_a"
        sub_a.mkdir()
        self._write_png(sub_a / "a1.png")
        sub_b = tmp_path / "sub_b"
        sub_b.mkdir()
        self._write_png(sub_b / "b1.png")
        self._write_png(sub_b / "b2.png")
        import os

        paths = ImagePath.collect_paths(str(tmp_path), True)
        basenames = [os.path.relpath(p, tmp_path) for p in paths]
        # root files first (alphabetical), then sub_a's files, then sub_b's files
        assert basenames == [
            "top1.png",
            "top2.png",
            os.path.join("sub_a", "a1.png"),
            os.path.join("sub_b", "b1.png"),
            os.path.join("sub_b", "b2.png"),
        ]

    def test_dfs_visits_subdirectories_alphabetically(self, tmp_path):
        # create subdirs out of order; they must be visited alphabetically
        for sub in ["zeta", "alpha", "mid"]:
            d = tmp_path / sub
            d.mkdir()
            self._write_png(d / "x.png")
        import os

        paths = ImagePath.collect_paths(str(tmp_path), True)
        parents = [os.path.basename(os.path.dirname(p)) for p in paths]
        assert parents == ["alpha", "mid", "zeta"]

    def test_dfs_loads_all_recursively(self, tmp_path):
        self._write_png(tmp_path / "root.png")
        sub = tmp_path / "sub"
        sub.mkdir()
        self._write_png(sub / "a.png")
        self._write_png(sub / "b.png")
        deep = sub / "deep"
        deep.mkdir()
        self._write_png(deep / "deep.png")
        images = self._load(str(tmp_path), include_subdirectories=True)
        assert len(images) == 4

    def test_dfs_files_sorted_within_each_directory(self, tmp_path):
        # within a dir, files come out alphabetical regardless of creation order
        for name in ["z.png", "m.png", "a.png"]:
            self._write_png(tmp_path / name)
        import os

        paths = ImagePath.collect_paths(str(tmp_path), True)
        assert [os.path.basename(p) for p in paths] == ["a.png", "m.png", "z.png"]

    # -- robustness ---------------------------------------------------------
    def test_load_empty_directory_returns_empty_list(self, tmp_path):
        assert self._load(str(tmp_path)) == []

    def test_load_nonexistent_directory_returns_empty_list(self):
        assert self._load("/definitely/does/not/exist/xyz") == []

    def test_load_empty_string_returns_empty_list(self):
        assert self._load("") == []

    def test_load_returns_tuple_wrapping_list(self, tmp_path):
        result = self.NODE().load(str(tmp_path), False, 0, -1)
        assert isinstance(result, tuple)
        assert len(result) == 1
        assert isinstance(result[0], list)

    def test_load_skips_corrupt_image(self, tmp_path):
        # a valid png + a file with an image extension but garbage contents
        self._write_png(tmp_path / "good.png")
        (tmp_path / "bad.png").write_bytes(b"not really a png")
        images = self._load(str(tmp_path))
        assert len(images) == 1  # corrupt file skipped, good one loaded


class TestCSimpleImageSave:
    NODE = CSimpleImageSave

    # -- contract -----------------------------------------------------------
    def test_category(self):
        assert self.NODE.CATEGORY == "csimpletools/image"

    def test_return_types(self):
        assert self.NODE.RETURN_TYPES == ("IMAGE",)

    def test_return_names(self):
        assert self.NODE.RETURN_NAMES == ("image",)

    def test_function_name(self):
        assert self.NODE.FUNCTION == "save"

    def test_is_output_node(self):
        assert self.NODE.OUTPUT_NODE is True

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert {"image", "directory", "filename_prefix", "filename_suffix"} <= set(required)
        assert required["image"] == ("IMAGE",)
        assert required["directory"][0] == "STRING"
        assert required["filename_prefix"][0] == "STRING"
        assert required["filename_suffix"][0] == "STRING"

    def test_is_changed_forces_rerun(self):
        import math

        value = self.NODE.IS_CHANGED(self._img(), "/some/dir", "prefix", "")
        assert isinstance(value, float)
        assert math.isnan(value)
        assert value != value

    # -- helpers ------------------------------------------------------------
    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def _list_pngs(self, directory):
        import os

        return sorted(f for f in os.listdir(directory) if f.endswith(".png"))

    # -- behaviour: passthrough --------------------------------------------
    def test_save_passes_image_through_unchanged(self, tmp_path):
        image = self._img()
        (result,) = self.NODE().save(image, str(tmp_path), "img", "")
        assert result is image  # exact same object

    def test_save_batch_passthrough_preserved(self, tmp_path):
        image = self._img(batch=3)
        (result,) = self.NODE().save(image, str(tmp_path), "img", "")
        assert result is image
        assert result.shape == (3, 4, 4, 3)

    def test_save_rgba_image_keeps_alpha(self, tmp_path):
        from PIL import Image as PILImage

        # 两个像素的 alpha 不同，写死 RGB 模式会按字节错位解码
        rgba = torch.zeros(1, 1, 2, 4, dtype=torch.float32)
        rgba[0, 0, 0] = torch.tensor([1.0, 0.0, 0.0, 1.0])
        rgba[0, 0, 1] = torch.tensor([0.0, 1.0, 0.0, 0.5])
        self.NODE().save(rgba, str(tmp_path), "img", "")
        loaded = PILImage.open(tmp_path / "img_0001.png")
        assert loaded.mode == "RGBA"
        assert loaded.getpixel((0, 0)) == (255, 0, 0, 255)
        assert loaded.getpixel((1, 0)) == (0, 255, 0, 128)

    def test_save_grayscale_image_keeps_single_channel(self, tmp_path):
        from PIL import Image as PILImage

        gray = torch.full((1, 2, 2, 1), 0.5, dtype=torch.float32)
        self.NODE().save(gray, str(tmp_path), "img", "")
        loaded = PILImage.open(tmp_path / "img_0001.png")
        assert loaded.mode == "L"
        assert loaded.getpixel((0, 0)) == 128

    # -- behaviour: conflict-incrementing index (no overwrite) -------------
    def test_save_starts_at_index_1(self, tmp_path):
        self.NODE().save(self._img(), str(tmp_path), "frame", "")
        assert self._list_pngs(tmp_path) == ["frame_0001.png"]

    def test_save_with_suffix_appends_suffix(self, tmp_path):
        self.NODE().save(self._img(), str(tmp_path), "frame", "final")
        assert self._list_pngs(tmp_path) == ["frame_0001_final.png"]

    def test_save_with_empty_suffix_no_trailing_underscore(self, tmp_path):
        # empty suffix -> no trailing underscore (regression for naming)
        self.NODE().save(self._img(), str(tmp_path), "img", "")
        assert self._list_pngs(tmp_path) == ["img_0001.png"]

    def test_save_with_suffix_conflict_increments_index(self, tmp_path):
        # same prefix+suffix, two saves -> indices 1 and 2, suffix preserved, no overwrite
        self.NODE().save(self._img(), str(tmp_path), "frame", "final")
        self.NODE().save(self._img(), str(tmp_path), "frame", "final")
        assert self._list_pngs(tmp_path) == ["frame_0001_final.png", "frame_0002_final.png"]

    def test_save_no_overwrite_skips_existing(self, tmp_path):
        # pre-create frame_0001.png so the save must move to index 2
        (tmp_path / "frame_0001.png").write_bytes(b"existing")
        (result,) = self.NODE().save(self._img(), str(tmp_path), "frame", "")
        files = self._list_pngs(tmp_path)
        assert files == ["frame_0001.png", "frame_0002.png"]
        # the pre-existing file is untouched (still the placeholder bytes)
        assert (tmp_path / "frame_0001.png").read_bytes() == b"existing"
        assert result is not None  # passthrough unaffected

    def test_save_fills_gap_after_removed_file(self, tmp_path):
        # indices 1 and 3 exist; a single save should pick the first free = 2
        (tmp_path / "frame_0001.png").write_bytes(b"x")
        (tmp_path / "frame_0003.png").write_bytes(b"x")
        self.NODE().save(self._img(), str(tmp_path), "frame", "")
        assert "frame_0002.png" in self._list_pngs(tmp_path)
        assert "frame_0004.png" not in self._list_pngs(tmp_path)

    def test_save_batch_assigns_unique_indices(self, tmp_path):
        # a 3-image batch must produce 3 distinct, sequential, non-colliding files
        self.NODE().save(self._img(batch=3), str(tmp_path), "x", "")
        assert self._list_pngs(tmp_path) == ["x_0001.png", "x_0002.png", "x_0003.png"]

    def test_save_batch_skips_existing_indices(self, tmp_path):
        # existing files 1,2 -> batch of 2 must save to 3,4 (never overwrite)
        (tmp_path / "img_0001.png").write_bytes(b"a")
        (tmp_path / "img_0002.png").write_bytes(b"b")
        self.NODE().save(self._img(batch=2), str(tmp_path), "img", "")
        files = self._list_pngs(tmp_path)
        assert files == ["img_0001.png", "img_0002.png", "img_0003.png", "img_0004.png"]
        # originals untouched
        assert (tmp_path / "img_0001.png").read_bytes() == b"a"

    def test_save_rerun_does_not_overwrite(self, tmp_path):
        # run once -> 1 file; run again with same args -> second file at index 2
        self.NODE().save(self._img(), str(tmp_path), "frame", "")
        self.NODE().save(self._img(), str(tmp_path), "frame", "")
        assert self._list_pngs(tmp_path) == ["frame_0001.png", "frame_0002.png"]

    # -- behaviour: directory handling -------------------------------------
    def test_save_creates_missing_directory(self, tmp_path):
        target = tmp_path / "out" / "sub"
        self.NODE().save(self._img(), str(target), "img", "")
        assert target.is_dir()
        assert self._list_pngs(target) == ["img_0001.png"]

    def test_save_empty_directory_still_passthrough(self, tmp_path):
        # empty directory string: nothing saved, but image still passed through
        image = self._img()
        (result,) = self.NODE().save(image, "", "img", "")
        assert result is image
        assert self._list_pngs(tmp_path) == []

    # -- behaviour: output shape -------------------------------------------
    def test_save_returns_tuple(self, tmp_path):
        result = self.NODE().save(self._img(), str(tmp_path), "img", "")
        assert isinstance(result, tuple)
        assert len(result) == 1

    # -- unit: helpers ------------------------------------------------------
    def test_next_unique_path_returns_first_free(self, tmp_path):
        path, idx = _next_unique_path(str(tmp_path), "p", "")
        assert idx == 1
        assert path.endswith("p_0001.png")

    def test_next_unique_path_skips_taken(self, tmp_path):
        (tmp_path / "p_0001.png").write_bytes(b"")
        (tmp_path / "p_0002.png").write_bytes(b"")
        path, idx = _next_unique_path(str(tmp_path), "p", "")
        assert idx == 3
        assert path.endswith("p_0003.png")

    def test_next_unique_path_respects_start_index(self, tmp_path):
        path, idx = _next_unique_path(str(tmp_path), "p", "", start_index=10)
        assert idx == 10
        assert path.endswith("p_0010.png")

    def test_next_unique_path_includes_suffix(self, tmp_path):
        path, idx = _next_unique_path(str(tmp_path), "p", "final")
        assert idx == 1
        assert path.endswith("p_0001_final.png")

    def test_next_unique_path_suffix_skips_taken(self, tmp_path):
        (tmp_path / "p_0001_final.png").write_bytes(b"")
        path, idx = _next_unique_path(str(tmp_path), "p", "final")
        assert idx == 2
        assert path.endswith("p_0002_final.png")


class TestSaveHelpers:
    """Module-level helpers shared by CSimpleImageSave and CSimpleImageListSave."""

    def _img(self, batch=1):
        return torch.zeros(batch, 4, 4, 3, dtype=torch.float32)

    def test_build_filename_uses_4_digit_index(self):
        # both save nodes name files with the same 4-digit index
        assert _build_filename("img", 1, "") == "img_0001.png"
        assert _build_filename("img", 1, "final") == "img_0001_final.png"

    def test_build_unindexed_filename(self):
        # 不带序号的文件名：suffix 为空时没有多余的下划线
        assert _build_unindexed_filename("img", "") == "img.png"
        assert _build_unindexed_filename("img", "final") == "img_final.png"

    def test_build_stem(self):
        assert _build_stem("img", "") == "img"
        assert _build_stem("img", "final") == "img_final"

    def test_split_frames_batch(self):
        frames = _split_frames(self._img(batch=3))
        assert len(frames) == 3
        assert all(f.shape == (4, 4, 3) for f in frames)

    def test_split_frames_single_image(self):
        image = self._img()[0]
        frames = _split_frames(image)
        assert len(frames) == 1
        assert frames[0] is image

    def test_split_frames_rejects_non_tensor(self):
        assert _split_frames(None) == []
        assert _split_frames("not a tensor") == []
        assert _split_frames(self._img(batch=0)) == []
