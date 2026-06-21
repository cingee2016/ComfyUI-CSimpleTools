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

function syncOutputType(node) {
  if (!node || !node.outputs || !node.outputs.length || !node.inputs || !node.inputs[0]) return;
  const graph = getGraph();
  if (!graph) return;
  const slot = 0;
  const input = node.inputs[slot];
  const output = node.outputs[0];
  const hasLink = input.link != null;

  console.log("[CSimpleTools] syncOutputType: node=", node.id,
    "hasLink=", hasLink,
    "input.name=", input.name, "input.type=", input.type, "input.link=", input.link,
    "output.name=", output.name, "output.type=", output.type,
    "autoRenamed=", !!node.__csimpleAutoRenamed);

  if (hasLink) {
    const resolved = resolveInputType(graph, node, slot);
    console.log("[CSimpleTools] resolved=", resolved);
    if (output.name === VALUE_INPUT && input.name === VALUE_INPUT) {
      const newType = resolved || "*";
      const newName = resolved || VALUE_INPUT;
      output.type = newType;
      output.name = newName;
      output.label = newName;
      input.type = newType;
      input.name = newName;
      node.__csimpleAutoRenamed = true;
      if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
    }
  } else {
    if (node.__csimpleAutoRenamed) {
      output.type = "*";
      output.name = VALUE_INPUT;
      output.label = VALUE_INPUT;
      input.type = "*";
      input.name = VALUE_INPUT;
      node.__csimpleAutoRenamed = false;
      if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
    }
  }
}

function attachPassthrough(node) {
  if (!node || node.__csimplePassthroughAttached) return;
  node.__csimplePassthroughAttached = true;
  const original = node.onConnectionsChange;
  node.onConnectionsChange = function (...args) {
    const r = original ? original.apply(this, args) : undefined;
    syncOutputType(this);
    return r;
  };
  // Poll the input link so we detect connect/disconnect reliably.
  let lastLink = null;
  const poll = () => {
    if (!node.graph) return;
    const current = node.inputs[0] ? node.inputs[0].link : null;
    if (current !== lastLink) {
      lastLink = current;
      syncOutputType(node);
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);
  syncOutputType(node);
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
