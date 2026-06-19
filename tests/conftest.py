"""Shared pytest fixtures and ComfyUI environment mocking.

The node modules import cleanly without a real ComfyUI runtime (they use
stringly-typed input names), so we don't strictly need to mock ``comfy`` or the
top-level ``nodes`` package. We still expose this module as the canonical home
for fixtures and for any future environment stubs (e.g. if a node starts
importing ``comfy.utils``).

Keeping the fixtures here means every test file can rely on them without
explicit imports.
"""

import sys

import pytest
import torch

# ComfyUI ships its own top-level ``nodes`` package. If the real ComfyUI is on
# ``sys.path`` it would shadow *our* ``nodes`` package. We make the tests robust
# to that by ensuring the project root stays first on ``sys.path`` (pytest is
# configured with ``pythonpath = ["."]`` in pyproject.toml, but we belt-and-
# braces it here too). This is a no-op when ComfyUI is not installed.
_PROJECT_ROOT = "."
if sys.path and sys.path[0] != _PROJECT_ROOT:
    sys.path.insert(0, _PROJECT_ROOT)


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
