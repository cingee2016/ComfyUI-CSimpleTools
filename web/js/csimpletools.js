/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Customises CSimpleAnyPassthrough: when a wire is connected to the `value`
 * input, the output slot is relabelled/recoloured to the resolved data type
 * (e.g. wiring a STRING in shows "STRING" as the output name and uses the
 * STRING colour).
 *
 * Implementation note: the new ComfyUI Vue frontend (v1.12+ ) changed how
 * `beforeRegisterNodeDef` prototype-patching behaves (see frontend issue #2867),
 * so we deliberately avoid relying on it. Instead we use the instance-level
 * `nodeCreated` + `loadedGraphNode` hooks to attach the behaviour per-node,
 * which is robust across both the legacy and the new frontends.
 */
import { app } from "../../scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";
const PASSTHROUGH_NODE = "CSimpleAnyPassthrough";
const VALUE_INPUT = "value";

/**
 * Resolve a concrete type from a node input slot, walking upstream through any
 * wildcard ("*") passthrough nodes. Returns the type string (e.g. "STRING",
 * "IMAGE") or null if nothing concrete is connected.
 */
function resolveInputType(graph, node, inputSlot) {
  const input = node.inputs && node.inputs[inputSlot];
  if (!input || input.link == null) {
    return null;
  }
  const link = graph.links[input.link];
  if (!link) {
    return null;
  }
  const originNode = graph.getNodeById(link.origin_id);
  if (!originNode || !originNode.outputs) {
    return null;
  }
  const originSlot = originNode.outputs[link.origin_slot];
  if (!originSlot) {
    return null;
  }
  const t = originSlot.type;
  // Concrete type -> use it. Wildcard -> keep walking through that passthrough's inputs.
  if (t && t !== "*") {
    return t;
  }
  for (let i = 0; originNode.inputs && i < originNode.inputs.length; i++) {
    const resolved = resolveInputType(graph, originNode, i);
    if (resolved) {
      return resolved;
    }
  }
  return null;
}

/** Find the index of the `value` input on a passthrough node. */
function findValueInput(node) {
  if (!node.inputs) {
    return -1;
  }
  return node.inputs.findIndex((i) => i && i.name === VALUE_INPUT);
}

/** Re-sync the output slot type/label to the currently-connected value type. */
function syncPassthroughOutput(node) {
  if (!node || !node.outputs || !node.outputs.length) {
    return;
  }
  const graph = app.graph;
  if (!graph) {
    return;
  }
  const slot = findValueInput(node);
  let resolved = null;
  if (slot >= 0) {
    resolved = resolveInputType(graph, node, slot);
  }
  const newType = resolved || "*";
  const newName = resolved || "value";
  const output = node.outputs[0];
  if (output.type === newType && output.name === newName) {
    return; // nothing to do
  }
  output.type = newType;
  // Show the type name (e.g. "STRING") when connected; revert to "value" when
  // disconnected or unresolved.
  output.name = newName;
  output.label = newName;
  // Force the node to repaint its slots with the new type/colour.
  if (node.setDirtyCanvas) {
    node.setDirtyCanvas(true, true);
  }
}

/** Attach connection handling to a node instance (idempotent). */
function attachPassthrough(node) {
  if (!node || node.__csimplePassthroughAttached) {
    return;
  }
  node.__csimplePassthroughAttached = true;

  const originalOnConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
    const result = originalOnConnectionsChange
      ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
      : undefined;
    syncPassthroughOutput(this);
    return result;
  };

  // Sync once now (node may already be wired when created/loaded).
  syncPassthroughOutput(node);
}

/** Walk every node in the graph and attach to any passthroughs not yet handled. */
function attachAllInGraph() {
  const graph = app.graph;
  if (!graph || !graph._nodes) {
    return;
  }
  for (const node of graph._nodes) {
    if (node && node.type === PASSTHROUGH_NODE) {
      attachPassthrough(node);
    }
  }
}

app.registerExtension({
  name: EXTENSION_ID,

  /** Called for every NEW node instance (dragged onto canvas). */
  async nodeCreated(node) {
    if (node && node.type === PASSTHROUGH_NODE) {
      attachPassthrough(node);
    }
  },

  /** Called for nodes loaded from a saved workflow JSON. */
  async loadedGraphNode(node) {
    if (node && node.type === PASSTHROUGH_NODE) {
      attachPassthrough(node);
    }
  },

  /** Final fallback: after the app boots, sweep the whole graph. This catches
   *  nodes that were created/loaded before the hooks above ran (timing varies
   *  across frontend versions) so the output always reflects the input. */
  async setup() {
    setTimeout(attachAllInGraph, 0);
    // Also re-sweep shortly after, once the graph is fully populated.
    setTimeout(attachAllInGraph, 256);
  },
});

