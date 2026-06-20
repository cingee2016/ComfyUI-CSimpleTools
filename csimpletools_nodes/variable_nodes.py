"""Variable nodes for ComfyUI-CSimpleTools.

Category: ``csimpletools/variables``

A name-based value broadcast:

* :class:`CSimpleSetVariable` — store a value under a UNIQUE name and pass it
  through unchanged. Uniqueness of variable names is enforced by the frontend
  (auto-rename on duplicate/paste), so at most one Set per name exists in a
  graph.
* :class:`CSimpleGetVariable` — read a variable by name. When the matching Set
  exists, the frontend redirects Get's output to that Set's ``value`` output
  (graph link redirection), which BOTH guarantees the Set runs first AND drives
  the value — so the backend ``get()`` is effectively only reached when the Set
  is absent (bypassed/muted/cache-skipped), in which case it returns ``None``.

Outputs are wildcard ``*`` so the frontend relabels them to the connected
value's real type (see web/js/csimpletools.js).
"""

from __future__ import annotations

# ComfyUI wildcard / "any" type.
ANY = "*"


class CSimpleSetVariable:
    """Store a value under a unique name and pass it through unchanged.

    Inputs:
    * ``value`` (any) — the value to store (also returned verbatim so Get nodes
      can read it via graph redirection).
    * ``name`` (STRING) — the variable name; must be unique across Set nodes
      (enforced by the frontend on rename/paste).

    Output: ``value``, unchanged. Never raises.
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

    def set(self, value=None, name=""):  # noqa: ANN001
        # value is broadcast purely via graph redirection; the name widget only
        # exists to give Get nodes a stable lookup key. Passing value through
        # unchanged is the whole point.
        print(f"[CSimpleTools] SetVariable executed (name={name!r}, value_type={type(value).__name__})")  # noqa: T201 - diagnostic
        del name
        return (value,)


class CSimpleGetVariable:
    """Read a variable by name; return None when its Set is absent.

    Inputs:
    * ``variable`` (STRING, dropdown) — the variable name to read; options are
      populated by the frontend from the Set nodes in the graph.

    Output: when the matching Set exists, the frontend redirects this node's
    output to that Set's ``value`` output (so the Set runs first and drives the
    value). The backend ``get()`` is only executed when the Set is absent
    (bypassed/muted/cache-skipped), in which case it returns ``None``.
    Never raises.
    """

    CATEGORY = "csimpletools/variables"
    RETURN_TYPES = (ANY,)
    RETURN_NAMES = ("value",)
    FUNCTION = "get"

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "variable": ("STRING", {"default": ""}),
            },
        }

    def get(self, variable=""):  # noqa: ANN001
        # Reached only when no matching Set is wired (frontend redirection fell
        # through). Per design: return None.
        print(f"[CSimpleTools] GetVariable BACKEND ran (variable={variable!r}) -> None (no Set resolved)")  # noqa: T201 - diagnostic
        del variable
        return (None,)
