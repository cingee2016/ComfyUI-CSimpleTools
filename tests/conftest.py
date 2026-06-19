"""Shared pytest fixtures.

The node modules import cleanly without a real ComfyUI runtime (they use
stringly-typed input names), so no environment mocking is required. The
project root is on ``sys.path`` via the ``pythonpath = ["."]`` setting in
pyproject.toml, which lets ``import csimpletools_nodes`` resolve in tests.

This module is the canonical home for fixtures shared across test files.
"""

import pytest
import torch


@pytest.fixture
def sample_image_tensor():
    """Return a small ComfyUI-shaped image tensor.

    Shape ``[B, H, W, C]`` with batch=1, 4x4 pixels, 3 channels, values in
    ``[0, 1]``. Small on purpose: tests should be fast and deterministic.
    """
    return torch.zeros(1, 4, 4, 3, dtype=torch.float32)


@pytest.fixture
def sample_image_batch():
    """Return a small batched image tensor (batch=2)."""
    return torch.zeros(2, 4, 4, 3, dtype=torch.float32)
