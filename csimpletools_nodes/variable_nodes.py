"""Variable nodes for ComfyUI-CSimpleTools.

Category: ``csimpletools/variables``

A small name->value registry shared across nodes within a single prompt run:

* :class:`CSimpleSetVariable`    — write a value under a name (first writer wins
  per name; unique naming is enforced by the frontend).
* :class:`CSimpleUpdateVariable` — overwrite an existing variable, with type
  checking (only the same type may overwrite).
* :class:`CSimpleGetVariable`    — read a variable by name; falls back to the
  ``default`` input, then to ``None``.

Outputs are wildcard ``*`` so the frontend can relabel them to the connected
value's real type (see web/js/csimpletools.js).

Execution ordering: ComfyUI only guarantees node ordering through wired
dependencies. To guarantee a Set runs before a Get, wire the Set's ``value``
output into the Get's ``default`` input — that edge both forces the order and
provides the fallback value. When a Set is bypassed/muted/cache-skipped it does
not run, its variable is absent, and Get falls back to ``default`` then ``None``.
"""

from __future__ import annotations

# ComfyUI wildcard / "any" type.
ANY = "*"

# Module-level variable registry, shared across all variable nodes during a
# single prompt run. Reset between prompts via the prompt hook registered in the
# package root __init__.py (server.PromptServer.instance.add_on_prompt_handler).
# Each entry: name -> {"value": <any>, "type": <str>}.
_VARIABLES: dict[str, dict] = {}


def _resolve_type(value) -> str:  # noqa: ANN001 - best-effort, must not raise
    """Best-effort ComfyUI type string for ``value``.

    Used to record the stored type so :class:`CSimpleUpdateVariable` can enforce
    that a variable is only overwritten by a value of the same type. Falls back
    to the wildcard ``"*"`` for anything we can't classify (including ``None``),
    which disables type checking for that variable.
    """
    if value is None:
        return ANY
    # bool is a subclass of int — check it first.
    if isinstance(value, bool):
        return "BOOLEAN"
    if isinstance(value, str):
        return "STRING"
    if isinstance(value, int):
        return "INT"
    if isinstance(value, float):
        return "FLOAT"
    # Image / mask tensors are 4D / 3D float tensors. We avoid importing torch
    # at module load (keeps offline tests cheap); check duck-typed shape.
    ndim = getattr(value, "ndim", None)
    shape = getattr(value, "shape", None)
    if ndim == 4 or (ndim == 3 and shape is not None):
        return "IMAGE"
    return ANY


class CSimpleSetVariable:
    """Store a value under a name and pass it through unchanged.

    Inputs:
    * ``value`` (any) — the value to store (also returned verbatim so it can be
      wired onward and used to force execution order).
    * ``name`` (STRING) — the variable name; must be unique across Set/Update
      nodes (uniqueness is enforced by the frontend on rename/paste).

    Output: ``value``, unchanged.

    If ``name`` is empty or ``value`` is ``None``, nothing is stored (no-op);
    the value is still passed through. This never raises.
    """

    CATEGORY = "csimpletools/variables"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "set"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "value": (ANY, {}),
                "name": ("STRING", {"default": ""}),
            },
        }

    def _store(self, value, name):  # noqa: ANN001, ANN202 - pure seam for testing
        """Write ``value`` under ``name`` if both are usable. No-op otherwise."""
        if not name or value is None:
            return
        _VARIABLES[name] = {"value": value, "type": _resolve_type(value)}

    def set(self, value=None, name=""):  # noqa: ANN001
        self._store(value, name)
        return (value,)


class CSimpleUpdateVariable:
    """Overwrite an existing variable, enforcing same-type updates.

    Same contract as :class:`CSimpleSetVariable`, but a variable may be updated
    repeatedly by name. The new value's resolved type must match the stored
    type (wildcard-stored variables accept any type). On a type mismatch the
    update is skipped (a message is printed) and the value is still passed
    through unchanged — this never raises.
    """

    CATEGORY = "csimpletools/variables"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "update"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "value": (ANY, {}),
                "name": ("STRING", {"default": ""}),
            },
        }

    def _update(self, value, name):  # noqa: ANN001, ANN202 - pure seam for testing
        """Overwrite ``name`` with ``value`` if the type matches.

        Returns the new type that is now stored under ``name`` (or the current
        stored type if skipped). No-op (returns ANY) when ``name``/``value`` are
        unusable. Never raises.
        """
        if not name or value is None:
            return ANY
        existing = _VARIABLES.get(name)
        new_type = _resolve_type(value)
        if existing is not None:
            old_type = existing.get("type", ANY)
            if old_type != ANY and new_type != ANY and old_type != new_type:
                print(  # noqa: T201 - informational; never raises
                    f"[CSimpleTools] UpdateVariable '{name}': type mismatch "
                    f"(stored {old_type}, got {new_type}); update skipped."
                )
                return old_type
        _VARIABLES[name] = {"value": value, "type": new_type}
        return new_type

    def update(self, value=None, name=""):  # noqa: ANN001
        self._update(value, name)
        return (value,)


class CSimpleGetVariable:
    """Read a stored variable by name with a graceful fallback.

    Inputs:
    * ``default`` (any) — fallback value, typically wired from the matching
      Set/Update node's output (this wiring also forces Set to run first).
    * ``variable`` (STRING, dropdown) — the variable name to read; options are
      populated by the frontend from the Set/Update nodes in the graph.

    Output: the stored variable if present, else ``default`` if it is not
    ``None``, else ``None``. Never raises.
    """

    CATEGORY = "csimpletools/variables"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "get"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "optional": {
                "default": (ANY, {}),
                "variable": ("STRING", {"default": ""}),
            },
        }

    def _get(self, default, variable):  # noqa: ANN001, ANN202 - pure seam for testing
        """Return the stored value, the default, or None — in that order."""
        if variable and variable in _VARIABLES:
            return _VARIABLES[variable]["value"]
        if default is not None:
            return default
        return None

    def get(self, default=None, variable=""):  # noqa: ANN001
        return (self._get(default, variable),)
