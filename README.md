# ComfyUI-CSimpleTools

A collection of [ComfyUI](https://github.com/comfyanonymous/ComfyUI) custom nodes for image processing and workflow automation.

> **Status:** scaffolding. The project structure, tooling, and test suite are
> in place. Node implementations are currently **pass-through stubs** — real
> logic will be filled in incrementally.

## Features

### Image processing (`csimpletools/image`)
| Node | Description |
|------|-------------|
| **CSimple Image Resize** | Resize an image tensor to a target width/height (stub: pass-through). |
| **CSimple Image Filter** | Apply a named filter (blur/sharpen/grayscale/invert) with a strength knob (stub: pass-through). |

### Workflow tools (`csimpletools/workflow`)
| Node | Description |
|------|-------------|
| **CSimple Batch Process** | Pass-through helper for batching operations. |
| **CSimple Condition Route** | Route one of two inputs through based on a boolean condition (implemented). |
| **CSimple Show Text List** | Merge one or more text inputs into a single multi-line string and display it. |

## Installation

### Into ComfyUI (end users)
Clone this repository into ComfyUI's `custom_nodes` directory:

```bash
cd ComfyUI/custom_nodes
git clone <this-repo-url> ComfyUI-CSimpleTools
```

Then restart ComfyUI. [ComfyUI-Manager](https://github.com/ltdrdata/ComfyUI-Manager)
will read `requirements.txt` and install the runtime dependencies
(`numpy`, `torch`) automatically.

### For development
This project uses [uv](https://docs.astral.sh/uv/) for dependency management.

```bash
git clone <this-repo-url> ComfyUI-CSimpleTools
cd ComfyUI-CSimpleTools
uv sync                 # create .venv and install all (dev) dependencies
```

## Development

```bash
# Format and lint
uv run ruff format .
uv run ruff check .

# Run the test suite
uv run pytest tests/ -v

# Coverage report
uv run pytest --cov=nodes tests/
```

### Project layout

```
ComfyUI-CSimpleTools/
├── __init__.py            # ComfyUI entry point (NODE_CLASS_MAPPINGS, WEB_DIRECTORY)
├── nodes/                 # All node implementations
│   ├── __init__.py        # Node registry / mappings
│   ├── image_nodes.py     # csimpletools/image nodes
│   └── workflow_nodes.py  # csimpletools/workflow nodes
├── tests/                 # Offline unit tests (pytest)
├── web/js/                # Optional frontend extension
├── pyproject.toml         # Project + tool config (uv, ruff, pytest, coverage, mypy)
├── ruff.toml              # Standalone ruff config
├── requirements.txt       # Minimal runtime deps for ComfyUI-Manager
└── uv.lock                # Locked dependencies (committed)
```

### Design notes
- **Single-layer flat architecture** — node code lives in two files under
  `nodes/`, easy to navigate while the node count stays small.
- **Offline-testable** — nodes use stringly-typed input names so the test suite
  runs without a ComfyUI runtime.
- **Stub seams** — each node keeps its real logic in a private `_*` method, so
  implementations can be filled in without touching the public contract.

## Compatibility
Python 3.8+. ComfyUI compatibility is on a best-effort basis; no specific
ComfyUI version is pinned.

## License
[MIT](LICENSE).
