/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Customises CSimpleAnyPassthrough: when a wire is connected to the `value`
 * input, the output slot is relabelled/recoloured to the resolved data type
 * (e.g. wiring a STRING in shows "STRING" as the output name and uses the
 * STRING colour).
 *
 * Why this structure: on the new Vue frontend, the per-node hooks
 * (nodeCreated / loadedGraphNode / onConnectionsChange) are not reliably fired
 * for freshly-created nodes. So instead of depending on hooks we:
 *   - run a low-frequency (500ms) sweep that attaches to any passthrough node
 *     found in the graph (idempotent),
 *   - each attached node polls its `value` input's link id every animation
 *     frame and re-syncs on change.
 * This makes the feature independent of which hooks the frontend fires.
 */
import { app } from "/scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";
const PASSTHROUGH_NODE = "CSimpleAnyPassthrough";
const VALUE_INPUT = "value";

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
  const graph = getGraph();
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

  // Robust fallback: onConnectionsChange is not always fired on the new frontend
  // (esp. for freshly-created nodes). Poll the `value` input's link id each
  // animation frame and re-sync whenever it changes. Cheap (a single property
  // compare per frame) and self-stops if the node leaves the graph.
  let lastValueLink = null;
  const poll = () => {
    if (!node.graph) {
      return; // node removed from canvas; stop polling
    }
    const slot = findValueInput(node);
    const currentLink = slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
    if (currentLink !== lastValueLink) {
      lastValueLink = currentLink;
      syncPassthroughOutput(node);
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);

  syncPassthroughOutput(node);
}

/** Walk every node in the graph and attach to any passthroughs not yet handled.
 *  Idempotent: already-attached nodes are skipped. */
function attachAllInGraph() {
  const graph = getGraph();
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

  async nodeCreated(node) {
    if (node && node.type === PASSTHROUGH_NODE) {
      attachPassthrough(node);
    }
  },

  async loadedGraphNode(node) {
    if (node && node.type === PASSTHROUGH_NODE) {
      attachPassthrough(node);
    }
  },

  async setup() {
    // Initial sweeps at increasing delays (graph may not be populated yet).
    setTimeout(attachAllInGraph, 0);
    setTimeout(attachAllInGraph, 128);
    setTimeout(attachAllInGraph, 512);
    // Continuously sweep so passthrough nodes created later (dragged onto the
    // canvas) get attached even if nodeCreated/loadedGraphNode don't fire on
    // this frontend. attachPassthrough() is idempotent and each attached node
    // then polls its own value-link every frame, so this only needs to run
    // occasionally. Cheap: a linear scan of graph._nodes.
    setInterval(attachAllInGraph, 500);
  },
});
