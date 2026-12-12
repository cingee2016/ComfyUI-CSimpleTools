/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * CSimpleAnyPassthrough — relabel/recolour its OUTPUT slot to the type wired
 * into its `value` input (so wiring a STRING in shows "STRING" on the output).
 * Driven by the hook-independent runtime (500ms sweep + per-frame input-link
 * poll) since on the new Vue frontend per-node hooks are not reliably fired
 * for freshly-created nodes.
 *
 * SetNode/GetNode have been moved to the feature/getset_dev_0.1 branch.
 *
 * CSimpleFormattedString — keep its lettered inputs (a, b, c, ...) in step
 * with the `input_count` widget. The backend declares all 26 letters; here
 * the node only carries the first `input_count` of them, so slots are
 * added/removed rather than hidden (the canvas does not honour a `hidden`
 * flag on slots). Same hook-independent sweep as a safety net.
 */
import { app } from "/scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";

// ===========================================================================
// Shared helpers
// ===========================================================================

/** Get the active graph robustly across frontends. */
function getGraph() {
  try {
    if (app.canvas && typeof app.canvas.getCurrentGraph === "function") {
      const g = app.canvas.getCurrentGraph();
      if (g) return g;
    }
  } catch (e) {
    /* fall through */
  }
  return app.graph || null;
}

/** Find a widget by name on a node. */
function findWidget(node, name) {
  if (!node.widgets) return null;
  return node.widgets.find((w) => w && w.name === name) || null;
}

/** Resolve a concrete type from a node input slot, walking upstream through any
 *  wildcard ("*") nodes. Returns a type string or null. */
function resolveInputType(graph, node, inputSlot) {
  const input = node.inputs && node.inputs[inputSlot];
  if (!input || input.link == null) return null;
  const link = graph.links[input.link];
  if (!link) return null;
  const originNode = graph.getNodeById(link.origin_id);
  if (!originNode || !originNode.outputs) return null;
  const originSlot = originNode.outputs[link.origin_slot];
  if (!originSlot) return null;
  const t = originSlot.type;
  if (t && t !== "*") return t;
  // wildcard upstream: walk the Set/Get node's own input
  if (originNode.type === "CSimpleSetNode" && originNode.inputs) {
    const idx = originNode.inputs.findIndex((i) => i && i.name === "value");
    if (idx >= 0) return resolveInputType(graph, originNode, idx);
  }
  return null;
}

// ===========================================================================
// CSimpleAnyPassthrough — dynamic output type (hook-independent runtime)
// ===========================================================================

const DYNAMIC_TYPE_NODES = ["CSimpleAnyPassthrough", "CSimpleAnyReroute"];
const VALUE_INPUT = "value";

function findInput(node, name) {
  if (!node.inputs) return -1;
  return node.inputs.findIndex((i) => i && i.name === name);
}

function needChangeLabel(slot) {
  const label = slot.label;
  const auto_label = slot.auto_label;
  if (label === "" || label === "*" || label === "value") {
    return true;
  }
  if (auto_label === undefined) {
    return true;
  }
  return label === auto_label;
}

function syncPassthroughOutput(node) {
  if (!node || !node.outputs || !node.outputs.length || !node.inputs) return;
  const graph = getGraph();
  if (!graph) return;
  // Find the value input slot by index (stable) — NOT by name, because we
  // rename the slot's label below, which would break name-based lookup on
  // subsequent calls (the "reconnect doesn't sync" bug).
  const slot = findInput(node, VALUE_INPUT);
  if (slot < 0) return;
  let resolved = null;
  if (node.inputs[slot]) resolved = resolveInputType(graph, node, slot);
  const newType = resolved || "*";
  const newName = resolved || VALUE_INPUT;
  let changed = false;
  // mirror type onto the input slot (keep name stable for lookups; use label
  // for display so the port shows the type without breaking findInput)
  const input = node.inputs[slot];
  if (input.type !== newType) {
    input.type = newType;
    changed = true;
  }
  if (resolved) {
    if (input.label !== newType) {
      if(needChangeLabel(input)) {
        input.label = newType;
      }
      input.auto_label = newType;
      changed = true;
    }
  } else {
    if (input.label) {
      if(needChangeLabel(input)) {
        input.label = "";
      }
      input.auto_label = "";
      changed = true;
    }
  }
  // mirror type + name onto the output slot
  const output = node.outputs[0];
  if (output.type !== newType) {
    output.type = newType;
    changed = true;
  }
  if (output.name !== newName) {
    output.name = newName;
    changed = true;
  }
  if (output.label !== newName) {
    if (needChangeLabel(output)) {
      output.label = newName;
    }
    output.auto_label = newType;
    changed = true;
  }
  if (changed && node.setDirtyCanvas) node.setDirtyCanvas(true, true);
}

function attachPassthrough(node) {
  if (!node || node.__csimplePassthroughAttached) return;
  node.__csimplePassthroughAttached = true;
  const original = node.onConnectionsChange;
  node.onConnectionsChange = function (...args) {
    const r = original ? original.apply(this, args) : undefined;
    syncPassthroughOutput(this);
    return r;
  };
  let lastLink = null;
  const poll = () => {
    if (!node.graph) return;
    const slot = findInput(node, VALUE_INPUT);
    const current =
      slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
    if (current !== lastLink) {
      lastLink = current;
      syncPassthroughOutput(node);
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);
  syncPassthroughOutput(node);
}

function attachAllPassthrough() {
  const graph = getGraph();
  if (!graph || !graph._nodes) return;
  for (const node of graph._nodes) {
    if (node && DYNAMIC_TYPE_NODES.includes(node.type)) attachPassthrough(node);
  }
}

app.registerExtension({
  name: EXTENSION_ID,
  async nodeCreated(node) {
    if (node && DYNAMIC_TYPE_NODES.includes(node.type)) attachPassthrough(node);
  },
  async loadedGraphNode(node) {
    if (node && DYNAMIC_TYPE_NODES.includes(node.type)) attachPassthrough(node);
  },
  async setup() {
    setTimeout(attachAllPassthrough, 0);
    setTimeout(attachAllPassthrough, 128);
    setTimeout(attachAllPassthrough, 512);
    setInterval(attachAllPassthrough, 500);
  },
});

// ===========================================================================
// CSimpleFormattedString — lettered inputs a..z follow the `input_count` widget
// ===========================================================================

const FORMATTED_STRING_NODE = "CSimpleFormattedString";
const FORMATTED_STRING_COUNT_WIDGET = "input_count";
const FORMATTED_STRING_INPUT_NAMES = "abcdefghijklmnopqrstuvwxyz".split("");

/** Add/remove the lettered slots so exactly `input_count` of them remain. */
function syncInputCount(node) {
  if (!node || !node.inputs) return;
  const widget = findWidget(node, FORMATTED_STRING_COUNT_WIDGET);
  if (!widget) return;
  const max = FORMATTED_STRING_INPUT_NAMES.length;
  const count = Math.max(0, Math.min(max, Number(widget.value) || 0));
  // Removing a slot also drops its link, so a letter beyond `input_count` can
  // never reach the backend still wired.
  for (let i = node.inputs.length - 1; i >= 0; i--) {
    const input = node.inputs[i];
    if (input && FORMATTED_STRING_INPUT_NAMES.indexOf(input.name) >= count) {
      node.removeInput(i);
    }
  }
  // Lettered slots always sit at the tail of `inputs`, so appending keeps them
  // in letter order.
  for (let i = 0; i < count; i++) {
    const name = FORMATTED_STRING_INPUT_NAMES[i];
    if (!node.inputs.some((input) => input && input.name === name)) {
      node.addInput(name, "*");
    }
  }
}

function attachInputCount(node) {
  if (!node) return;
  syncInputCount(node);
  const widget = findWidget(node, FORMATTED_STRING_COUNT_WIDGET);
  // The widget may not exist yet on the first call; the sweep below retries.
  if (!widget || widget.__csimpleInputCountHooked) return;
  widget.__csimpleInputCountHooked = true;
  const original = widget.callback;
  widget.callback = function (...args) {
    const r = original ? original.apply(this, args) : undefined;
    syncInputCount(node);
    return r;
  };
}

function attachAllInputCount() {
  const graph = getGraph();
  if (!graph || !graph._nodes) return;
  for (const node of graph._nodes) {
    if (node && node.type === FORMATTED_STRING_NODE) attachInputCount(node);
  }
}

app.registerExtension({
  name: EXTENSION_ID + ".formatted_string",
  async nodeCreated(node) {
    if (node && node.type === FORMATTED_STRING_NODE) attachInputCount(node);
  },
  async loadedGraphNode(node) {
    if (node && node.type === FORMATTED_STRING_NODE) attachInputCount(node);
  },
  async setup() {
    setTimeout(attachAllInputCount, 0);
    setTimeout(attachAllInputCount, 128);
    setTimeout(attachAllInputCount, 512);
    setInterval(attachAllInputCount, 500);
  },
});

// ===========================================================================
// CSimpleShowTextList — render the merged text as an in-node read-only block
// ===========================================================================

const SHOW_TEXT_LIST_NODE = "CSimpleShowTextList";
const SHOW_TEXT_LIST_DOM_ID = "csimple-show-text-list-dom";

/** Render/refresh the merged-text block on a Show Text List node. */
function renderShowTextList(node) {
  if (!node || node.type !== SHOW_TEXT_LIST_NODE) return;
  let dom = node[SHOW_TEXT_LIST_DOM_ID];
  if (!dom) {
    dom = document.createElement("div");
    dom.style.background = "rgba(0,0,0,0.35)";
    dom.style.padding = "4px 6px";
    dom.style.marginTop = "2px";
    dom.style.fontFamily = "monospace";
    dom.style.fontVariantNumeric = "tabular-nums";
    dom.style.fontSize = "11px";
    dom.style.whiteSpace = "pre-wrap";
    dom.style.wordBreak = "break-word";
    dom.style.maxHeight = "200px";
    dom.style.overflow = "auto";
    dom.style.border = "1px solid rgba(255,255,255,0.15)";
    dom.textContent = "";
    node[SHOW_TEXT_LIST_DOM_ID] = dom;
    node.addDOMWidget?.(
      "show_text_list",
      "CSIMPLE_SHOW_TEXT_LIST",
      dom,
      { getValue: () => dom.textContent, setValue: () => {} }
    );
  }
  dom.textContent = node.__csimpleShowText ?? "";
  node.onResize?.(node.size);
  node.setDirtyCanvas?.(true, true);
}

app.registerExtension({
  name: EXTENSION_ID + ".show_text_list",
  async beforeRegisterNodeDef(_nodeType, data) {
    if (data.name !== SHOW_TEXT_LIST_NODE) return;
    // the block may be rendered before the first execution (empty).
    const onExecuted = data?.onExecuted;
    data.onExecuted = function (message) {
      const r = onExecuted ? onExecuted.apply(this, message) : undefined;
      try {
        const text =
          message &&
          message.ui &&
          (message.ui.text || (message.ui.text_list && message.ui.text_list[0]));
        this.__csimpleShowText = Array.isArray(text) ? text.join("\n") : text;
        renderShowTextList(this);
      } catch (e) {
        /* never let display break the execution flow */
      }
      return r;
    };
  },
  async nodeCreated(node) {
    if (node && node.type === SHOW_TEXT_LIST_NODE) {
      node.__csimpleShowText = "";
      renderShowTextList(node);
    }
  },
});
