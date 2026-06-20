/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Customises CSimpleAnyPassthrough: when a wire is connected to the `value`
 * input, the output slot is relabelled/recoloured to the resolved data type
 * (e.g. wiring a STRING in shows "STRING" as the output name and uses the
 * STRING colour).
 *
 * NOTE: this build logs diagnostic info to the browser console (search for
 * "CSimpleTools") so load / hook / resolve failures are easy to spot. The logs
 * are cheap and can be removed once the behaviour is confirmed working.
 */
import { app } from "/scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";
const PASSTHROUGH_NODE = "CSimpleAnyPassthrough";
const VALUE_INPUT = "value";

const log = (...args) => console.log("[CSimpleTools]", ...args);
const warn = (...args) => console.warn("[CSimpleTools]", ...args);

/** Get the active graph robustly across frontends. */
function getGraph() {
  try {
    if (app.canvas && typeof app.canvas.getCurrentGraph === "function") {
      const g = app.canvas.getCurrentGraph();
      if (g) return g;
    }
  } catch (e) {
    warn("getCurrentGraph failed", e);
  }
  return app.graph || null;
}

/**
 * Resolve a concrete type from a node input slot, walking upstream through any
 * wildcard ("*") passthrough nodes. Returns the type string or null.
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
  if (t && t !== "*") {
    return t;
  }
  // wildcard upstream -> keep walking that node's inputs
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
    warn("sync: no graph available");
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
  log("sync", node.id, "-> resolved:", resolved, "current:", output.type, output.name);
  if (output.type === newType && output.name === newName) {
    return;
  }
  output.type = newType;
  output.name = newName;
  output.label = newName;
  if (node.setDirtyCanvas) {
    node.setDirtyCanvas(true, true);
  }
}

function attachPassthrough(node) {
  if (!node || node.__csimplePassthroughAttached) {
    return;
  }
  node.__csimplePassthroughAttached = true;
  log("attach", node.id, "type=", node.type);

  const originalOnConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
    const result = originalOnConnectionsChange
      ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
      : undefined;
    syncPassthroughOutput(this);
    return result;
  };

  // Robust fallback: the new frontend sometimes doesn't fire onConnectionsChange
  // when a freshly-created node is wired (verified by logs — only the cold-load
  // sweep synced). Poll the `value` input's link id each animation frame and
  // re-sync whenever it changes. Cheap (a single property compare per frame) and
  // self-stops if the node is ever removed from the graph.
  let lastValueLink = null;
  const poll = () => {
    if (!node.graph) {
      // node removed from canvas; stop polling
      return;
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

function attachAllInGraph() {
  const graph = getGraph();
  if (!graph || !graph._nodes) {
    return;
  }
  let count = 0;
  let newlyAttached = 0;
  for (const node of graph._nodes) {
    if (node && node.type === PASSTHROUGH_NODE) {
      count++;
      if (!node.__csimplePassthroughAttached) {
        attachPassthrough(node);
        newlyAttached++;
      }
    }
  }
  // Only log when a sweep actually attaches something new, to avoid console spam
  // from the periodic sweep.
  if (newlyAttached > 0) {
    log("sweep attached", newlyAttached, "new node(s); total passthrough:", count);
  }
}

app.registerExtension({
  name: EXTENSION_ID,

  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData && nodeData.name === PASSTHROUGH_NODE) {
      log("beforeRegisterNodeDef matched", nodeData.name);
    }
  },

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
    log("setup: extension loaded, WEB_DIRECTORY js running");
    // Initial sweeps at increasing delays — hook timing varies by frontend.
    setTimeout(attachAllInGraph, 0);
    setTimeout(attachAllInGraph, 128);
    setTimeout(attachAllInGraph, 512);
    // Continuously sweep so passthrough nodes created later (dragged onto the
    // canvas) get attached even if nodeCreated/loadedGraphNode don't fire on
    // this frontend. attachPassthrough() is idempotent and each attached node
    // then polls its own value-link every frame, so this only needs to run
    // occasionally (every 500ms). Cheap: a linear scan of graph._nodes.
    setInterval(attachAllInGraph, 500);
  },
});

log("module evaluated");
