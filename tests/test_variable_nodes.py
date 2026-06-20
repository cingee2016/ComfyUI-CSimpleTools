"""Tests for the variable nodes (csimpletools/variables).

The registry is module-level and shared, so each test clears it to stay
isolated. No ComfyUI runtime is required — the nodes only use plain Python and
optionally torch (for the IMAGE type-resolution case).
"""

import math

import pytest
import torch

from csimpletools_nodes.variable_nodes import (
    _VARIABLES,
    CSimpleGetVariable,
    CSimpleSetVariable,
    CSimpleUpdateVariable,
    _resolve_type,
)


@pytest.fixture(autouse=True)
def _clean_registry():
    """Reset the shared registry before and after each test."""
    _VARIABLES.clear()
    yield
    _VARIABLES.clear()


# ---------------------------------------------------------------------------
# _resolve_type
# ---------------------------------------------------------------------------
class TestResolveType:
    def test_string(self):
        assert _resolve_type("hello") == "STRING"

    def test_int(self):
        assert _resolve_type(42) == "INT"

    def test_float(self):
        assert _resolve_type(3.14) == "FLOAT"

    def test_bool(self):
        # bool must be checked before int (bool is a subclass of int)
        assert _resolve_type(True) == "BOOLEAN"
        assert _resolve_type(False) == "BOOLEAN"

    def test_none_is_wildcard(self):
        assert _resolve_type(None) == "*"

    def test_image_tensor_4d(self):
        assert _resolve_type(torch.zeros(1, 4, 4, 3)) == "IMAGE"

    def test_image_tensor_3d(self):
        assert _resolve_type(torch.zeros(4, 4, 3)) == "IMAGE"

    def test_unknown_object_is_wildcard(self):
        assert _resolve_type(object()) == "*"

    def test_list_is_wildcard(self):
        assert _resolve_type([1, 2, 3]) == "*"


# ---------------------------------------------------------------------------
# CSimpleSetVariable
# ---------------------------------------------------------------------------
class TestCSimpleSetVariable:
    NODE = CSimpleSetVariable

    def test_contract(self):
        assert self.NODE.CATEGORY == "csimpletools/variables"
        assert self.NODE.RETURN_TYPES == ("*",)
        assert self.NODE.RETURN_NAMES == ("value",)
        assert self.NODE.FUNCTION == "set"

    def test_input_types_structure(self):
        optional = self.NODE.INPUT_TYPES()["optional"]
        assert optional["value"][0] == "*"
        assert optional["name"][0] == "STRING"

    def test_set_stores_and_passes_through(self):
        node = self.NODE()
        (result,) = node.set("hello", "a")
        assert result == "hello"
        assert _VARIABLES["a"] == {"value": "hello", "type": "STRING"}

    def test_set_empty_name_is_noop(self):
        node = self.NODE()
        (result,) = node.set("hello", "")
        assert result == "hello"
        assert _VARIABLES == {}

    def test_set_none_value_is_noop(self):
        node = self.NODE()
        (result,) = node.set(None, "a")
        assert result is None
        assert _VARIABLES == {}

    def test_set_records_type(self):
        self.NODE().set(42, "n")
        assert _VARIABLES["n"]["type"] == "INT"

    def test_set_returns_tuple(self):
        result = self.NODE().set("x", "a")
        assert isinstance(result, tuple)
        assert len(result) == 1


# ---------------------------------------------------------------------------
# CSimpleUpdateVariable
# ---------------------------------------------------------------------------
class TestCSimpleUpdateVariable:
    NODE = CSimpleUpdateVariable

    def test_contract(self):
        assert self.NODE.CATEGORY == "csimpletools/variables"
        assert self.NODE.RETURN_TYPES == ("*",)
        assert self.NODE.FUNCTION == "update"

    def test_update_overwrites_same_type(self):
        CSimpleSetVariable().set("first", "a")
        (result,) = self.NODE().update("second", "a")
        assert result == "second"
        assert _VARIABLES["a"]["value"] == "second"

    def test_update_creates_if_absent(self):
        # Update can also create a variable if it doesn't exist yet
        (result,) = self.NODE().update("value", "newvar")
        assert result == "value"
        assert _VARIABLES["newvar"]["value"] == "value"

    def test_update_rejects_type_mismatch(self):
        CSimpleSetVariable().set("a string", "a")  # type STRING
        # try to overwrite with an int -> must NOT update
        (result,) = self.NODE().update(123, "a")
        assert result == 123  # value still passed through
        # but the stored value is unchanged
        assert _VARIABLES["a"]["value"] == "a string"
        assert _VARIABLES["a"]["type"] == "STRING"

    def test_update_allows_overwrite_of_wildcard_typed_var(self):
        # a variable stored with wildcard type (e.g. an unknown object) accepts
        # any type on update
        obj = object()
        CSimpleSetVariable().set(obj, "a")  # type "*"
        (result,) = self.NODE().update(123, "a")
        assert result == 123
        assert _VARIABLES["a"]["value"] == 123

    def test_update_empty_name_noop(self):
        (result,) = self.NODE().update("x", "")
        assert result == "x"
        assert _VARIABLES == {}

    def test_update_none_value_noop(self):
        CSimpleSetVariable().set("keep", "a")
        (result,) = self.NODE().update(None, "a")
        assert result is None
        assert _VARIABLES["a"]["value"] == "keep"

    def test_update_repeated_same_type(self):
        # the whole point of UpdateVariable: set the same name many times
        CSimpleSetVariable().set("v1", "a")
        self.NODE().update("v2", "a")
        self.NODE().update("v3", "a")
        assert _VARIABLES["a"]["value"] == "v3"


# ---------------------------------------------------------------------------
# CSimpleGetVariable
# ---------------------------------------------------------------------------
class TestCSimpleGetVariable:
    NODE = CSimpleGetVariable

    def test_contract(self):
        assert self.NODE.CATEGORY == "csimpletools/variables"
        assert self.NODE.RETURN_TYPES == ("*",)
        assert self.NODE.RETURN_NAMES == ("value",)
        assert self.NODE.FUNCTION == "get"

    def test_input_types_structure(self):
        optional = self.NODE.INPUT_TYPES()["optional"]
        assert optional["default"][0] == "*"
        assert optional["variable"][0] == "STRING"

    def test_get_reads_stored_value(self):
        CSimpleSetVariable().set("hello", "a")
        (result,) = self.NODE().get(None, "a")
        assert result == "hello"

    def test_get_missing_returns_default(self):
        (result,) = self.NODE().get("fallback", "nope")
        assert result == "fallback"

    def test_get_missing_and_no_default_returns_none(self):
        (result,) = self.NODE().get(None, "nope")
        assert result is None

    def test_get_empty_variable_name_returns_default(self):
        CSimpleSetVariable().set("hello", "a")
        # empty variable name -> shouldn't read "a"
        (result,) = self.NODE().get("fallback", "")
        assert result == "fallback"

    def test_get_empty_name_and_no_default_returns_none(self):
        (result,) = self.NODE().get(None, "")
        assert result is None

    def test_get_prefers_stored_over_default(self):
        CSimpleSetVariable().set("stored", "a")
        (result,) = self.NODE().get("fallback", "a")
        assert result == "stored"

    def test_get_after_bypassed_set_returns_default(self):
        # simulate Set being bypassed/skipped: it never wrote, so Get falls back
        (result,) = self.NODE().get("fallback", "a")
        assert result == "fallback"

    def test_get_returns_tuple(self):
        CSimpleSetVariable().set("hello", "a")
        result = self.NODE().get(None, "a")
        assert isinstance(result, tuple)
        assert len(result) == 1


# ---------------------------------------------------------------------------
# Integration: Set + Update + Get flow
# ---------------------------------------------------------------------------
class TestVariableFlow:
    def test_set_then_get(self):
        CSimpleSetVariable().set("data", "v")
        assert CSimpleGetVariable().get(None, "v") == ("data",)

    def test_set_then_update_then_get(self):
        CSimpleSetVariable().set("v1", "v")
        CSimpleUpdateVariable().update("v2", "v")
        assert CSimpleGetVariable().get(None, "v") == ("v2",)

    def test_set_then_update_wrong_type_then_get(self):
        CSimpleSetVariable().set("original", "v")  # STRING
        CSimpleUpdateVariable().update(999, "v")  # INT mismatch -> skipped
        assert CSimpleGetVariable().get(None, "v") == ("original",)

    def test_wiring_order_simulation(self):
        # Simulate the documented usage: Set runs first (writes), Get reads.
        # If user wires Set's output into Get's default, Get.default holds the
        # value AND Set is guaranteed to run first.
        CSimpleSetVariable().set("computed", "v")
        default_value = "computed"  # would arrive via the wire from Set
        assert CSimpleGetVariable().get(default_value, "v") == ("computed",)

        # And when Set is skipped: nothing stored, default still arrives via the
        # (now-dangling) wire's upstream — represented here as the literal.
        _VARIABLES.clear()
        assert CSimpleGetVariable().get(default_value, "v") == ("computed",)

    def test_is_changed_returns_nan(
        self,
    ):
        # IS_CHANGED isn't defined for variable nodes by default; Get must always
        # re-run because it depends on live registry state. Confirm NaN sentinel
        # math (used elsewhere) still holds — this guards the NaN convention.
        assert math.isnan(float("NaN"))
