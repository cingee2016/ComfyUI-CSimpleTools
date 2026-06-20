"""Tests for the variable nodes (csimpletools/variables).

Architecture: value broadcast is done via frontend graph redirection
(Get.getInputLink returns the matching Set's value link), so the Python nodes
are intentionally minimal:

* SetVariable just passes its value through (the name widget exists only as a
  lookup key for Get's redirection).
* GetVariable.get() is only ever executed by the backend when NO matching Set
  is wired (redirection fell through) — and then it returns None.
"""

import pytest

from csimpletools_nodes.variable_nodes import ANY, CSimpleGetVariable, CSimpleSetVariable


# ---------------------------------------------------------------------------
# CSimpleSetVariable
# ---------------------------------------------------------------------------
class TestCSimpleSetVariable:
    NODE = CSimpleSetVariable

    def test_contract(self):
        assert self.NODE.CATEGORY == "csimpletools/variables"
        assert self.NODE.RETURN_TYPES == (ANY,)
        assert self.NODE.RETURN_NAMES == ("value",)
        assert self.NODE.FUNCTION == "set"

    def test_input_types_structure(self):
        optional = self.NODE.INPUT_TYPES()["optional"]
        assert optional["value"][0] == "*"
        assert optional["name"][0] == "STRING"

    @pytest.mark.parametrize("value", ["hello", 42, 3.14, True, None])
    def test_set_passes_value_through_unchanged(self, value):
        node = self.NODE()
        (result,) = node.set(value=value, name="a")
        assert result == value
        assert type(result) is type(value)

    def test_set_preserves_object_identity(self):
        obj = object()
        (result,) = self.NODE().set(value=obj, name="a")
        assert result is obj

    def test_set_preserves_tensor(self):
        import torch

        t = torch.zeros(2, 2, 3)
        (result,) = self.NODE().set(value=t, name="a")
        assert result is t

    def test_set_default_name_is_empty(self):
        # name has no backend effect; defaults to ""
        assert self.NODE.INPUT_TYPES()["optional"]["name"][1]["default"] == ""

    def test_set_returns_tuple(self):
        result = self.NODE().set(value="x", name="a")
        assert isinstance(result, tuple)
        assert len(result) == 1

    def test_set_none_value_passthrough(self):
        # disconnected value -> None passed through (no raise)
        (result,) = self.NODE().set(value=None, name="a")
        assert result is None


# ---------------------------------------------------------------------------
# CSimpleGetVariable
# ---------------------------------------------------------------------------
class TestCSimpleGetVariable:
    NODE = CSimpleGetVariable

    def test_contract(self):
        assert self.NODE.CATEGORY == "csimpletools/variables"
        assert self.NODE.RETURN_TYPES == (ANY,)
        assert self.NODE.RETURN_NAMES == ("value",)
        assert self.NODE.FUNCTION == "get"

    def test_input_types_structure(self):
        required = self.NODE.INPUT_TYPES()["required"]
        assert required["variable"][0] == "STRING"

    def test_get_returns_none_when_no_set(self):
        # The backend get() is only reached when no Set is wired (frontend
        # redirection fell through). Per design: return None.
        (result,) = self.NODE().get("somevar")
        assert result is None

    def test_get_empty_variable_returns_none(self):
        (result,) = self.NODE().get("")
        assert result is None

    def test_get_never_raises(self):
        # no matching Set -> None, never an exception
        (result,) = self.NODE().get("anything")
        assert result is None

    def test_get_returns_tuple(self):
        result = self.NODE().get("x")
        assert isinstance(result, tuple)
        assert len(result) == 1


# ---------------------------------------------------------------------------
# Integration note (documented, not testable without a graph runtime)
# ---------------------------------------------------------------------------
class TestArchitectureNotes:
    """The value-flow + ordering is implemented in the FRONTEND (graph
    redirection via Get.getInputLink) and cannot be unit-tested in isolation.
    These tests just assert the backend contract holds."""

    def test_set_is_pure_passthrough(self):
        # Whatever comes in goes out; the registry is gone.
        (out,) = CSimpleSetVariable().set(value="payload", name="v")
        assert out == "payload"

    def test_get_always_none_on_backend(self):
        # In a real run Get.get() is shadowed by the redirection; if the backend
        # is reached at all, the Set must be absent -> None.
        assert CSimpleGetVariable().get("v") == (None,)
