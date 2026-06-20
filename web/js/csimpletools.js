/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Two concerns, sharing one robust hook-independent runtime:
 *
 * 1. CSimpleAnyPassthrough / CSimpleSetVariable / CSimpleUpdateVariable /
 *    CSimpleGetVariable — relabel/recolour each node's OUTPUT slot to the type
 *    of whatever is wired into a watched INPUT slot (so wiring a STRING in shows
 *    "STRING" on the output, etc.).
 * 2. Variable-node extras: auto title ("Set_xxx"/"Get_xxx"/"Update_xxx"),
 *    a live dropdown on Get listing every Set/Update variable name, and
 *    auto-renaming (Set/Update) on duplicate to keep variable names unique.
 *
 * Why this structure: on the new Vue frontend the per-node hooks
 * (nodeCreated / loadedGraphNode / onConnectionsChange) are not reliably fired
 * for freshly-created nodes. So instead we:
 *   - run a low-frequency (500ms) sweep that attaches to any relevant node
 *     found in the graph (idempotent),
 *   - each attached node polls its watched input's link id + its name-widget
 *     value every animation frame and re-syncs on change.
 * This makes the feature independent of which hooks the frontend fires.
 */
import { app } from "/scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";

// Per-node-type configuration. watchInput = the input whose connection drives
// the output type. titlePrefix = auto-title prefix (null = no auto-title).
// nameWidget = the widget holding the variable name (drives title + dropdown).
// dropdown = this node has a variable-name dropdown to populate.
// uniqueName = enforce name uniqueness across Set+Update on paste/duplicate.
const NODE_CONFIGS = {
  CSimpleAnyPassthrough: { watchInput: "value", titlePrefix: null },
  CSimpleSetVariable: { watchInput: "value", titlePrefix: "Set", nameWidget: "name", uniqueName: true },
  CSimpleUpdateVariable: { watchInput: "value", titlePrefix: "Update", nameWidget: "name", uniqueName: true },
  CSimpleGetVariable: { watchInput: "default", titlePrefix: "Get", nameWidget: "variable", dropdown: true },
};

const VARIABLE_SOURCE_NODES = ["CSimpleSetVariable", "CSimpleUpdateVariable"];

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
 * wildcard ("*") passthrough nodes. Returns the type string (e.g. "STRING") or
 * null if nothing concrete is connected.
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
  // wildcard upstream -> keep walking that node's own watched input
  const cfg = NODE_CONFIGS[originNode.type];
  const watchName = cfg ? cfg.watchInput : null;
  if (watchName && originNode.inputs) {
    const idx = originNode.inputs.findIndex((i) => i && i.name === watchName);
    if (idx >= 0) {
      return resolveInputType(graph, originNode, idx);
    }
  }
  return null;
}

/** Find the index of a named input slot, or -1. */
function findInput(node, name) {
  if (!node.inputs) {
    return -1;
  }
  return node.inputs.findIndex((i) => i && i.name === name);
}

/** Find a widget by name. */
function findWidget(node, name) {
  if (!node.widgets) {
    return null;
  }
  return node.widgets.find((w) => w && w.name === name) || null;
}

/** Re-sync the output slot type/label to the watched input's connected type. */
function syncOutputType(node, cfg) {
  if (!node || !node.outputs || !node.outputs.length) {
    return;
  }
  const graph = getGraph();
  if (!graph) {
    return;
  }
  const slot = findInput(node, cfg.watchInput);
  let resolved = null;
  if (slot >= 0) {
    resolved = resolveInputType(graph, node, slot);
  }
  const newType = resolved || "*";
  const newName = resolved || cfg.watchInput;
  const output = node.outputs[0];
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

/** Set the node title to "<prefix>_<name>" (or revert to prefix/empty). */
function syncTitle(node, cfg) {
  if (!cfg.titlePrefix) {
    return;
  }
  const w = findWidget(node, cfg.nameWidget);
  const name = w ? String(w.value || "") : "";
  const newTitle = name ? `${cfg.titlePrefix}_${name}` : cfg.titlePrefix;
  if (node.title !== newTitle) {
    node.title = newTitle;
  }
}

/** Collect all variable names defined by Set/Update nodes in the graph. */
function collectVariableNames() {
  const graph = getGraph();
  if (!graph || !graph._nodes) {
    return [];
  }
  const names = new Set();
  for (const node of graph._nodes) {
    if (node && VARIABLE_SOURCE_NODES.includes(node.type)) {
      const cfg = NODE_CONFIGS[node.type];
      const w = findWidget(node, cfg.nameWidget);
      if (w && w.value) {
        names.add(String(w.value));
      }
    }
  }
  return [...names].sort();
}

/** Force a Get node's variable dropdown to re-read its dynamic options. */
function refreshDropdown(node, cfg) {
  if (!cfg.dropdown) {
    return;
  }
  const w = findWidget(node, cfg.nameWidget);
  if (!w) {
    return;
  }
  // Re-stamp a fresh options object with the live `values` getter so the Vue
  // combo re-extracts the option list. Remove/re-add the widget to nudge it.
  const opts = {
    get values() {
      return collectVariableNames();
    },
  };
  w.options = opts;
  const idx = node.widgets.indexOf(w);
  if (idx >= 0) {
    node.widgets.splice(idx, 1);
    node.widgets.splice(idx, 0, w);
  }
}

/**
 * Collect existing variable names from sibling Set/Update nodes (excluding the
 * given node). Used to enforce uniqueness.
 */
function existingNames(graph, exceptNode) {
  const names = new Set();
  if (!graph || !graph._nodes) {
    return names;
  }
  for (const node of graph._nodes) {
    if (node === exceptNode) {
      continue;
    }
    if (node && VARIABLE_SOURCE_NODES.includes(node.type)) {
      const cfg = NODE_CONFIGS[node.type];
      const w = findWidget(node, cfg.nameWidget);
      if (w && w.value) {
        names.add(String(w.value));
      }
    }
  }
  return names;
}

/**
 * Enforce a unique variable name on the node, appending _0, _1, ... on clash.
 * Returns true if the name was changed. Strips a trailing _N first only when
 * the node was just added (paste/clone), to avoid FOO_0_1_2 snowball.
 */
function validateName(node, cfg, justAdded) {
  const w = findWidget(node, cfg.nameWidget);
  if (!w || !w.value) {
    return false;
  }
  const graph = getGraph();
  const taken = existingNames(graph, node);
  let value = String(w.value);
  if (!taken.has(value)) {
    return false;
  }
  const base = justAdded ? value.replace(/_\d+$/, "") : value;
  let tries = 0;
  while (taken.has(value)) {
    value = `${base}_${tries}`;
    tries++;
  }
  w.value = value;
  return true;
}

/** Attach all behaviour to a node instance (idempotent). */
function attach(node, cfg) {
  if (!node || node.__csimpleAttached) {
    return;
  }
  node.__csimpleAttached = true;

  const originalOnConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
    const result = originalOnConnectionsChange
      ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
      : undefined;
    syncOutputType(this, cfg);
    return result;
  };

  // Initial one-time setup: uniqueness check on paste/clone, dropdown seed.
  node._csimpleJustAdded = true;
  if (cfg.uniqueName) {
    // run after the graph has the node (next tick)
    setTimeout(() => {
      if (node._csimpleJustAdded && !app.configuringGraph) {
        validateName(node, cfg, true);
        syncTitle(node, cfg);
        node._csimpleJustAdded = false;
      }
    }, 0);
  }

  // Poll every animation frame: re-sync output type when the watched input's
  // link changes, re-sync title when the name widget changes, refresh dropdown.
  // Cheap (a few property compares per frame) and self-stops on node removal.
  let lastLink = null;
  let lastName = null;
  const poll = () => {
    if (!node.graph) {
      return; // node removed from canvas
    }
    const slot = findInput(node, cfg.watchInput);
    const currentLink = slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
    if (currentLink !== lastLink) {
      lastLink = currentLink;
      syncOutputType(node, cfg);
    }
    const w = findWidget(node, cfg.nameWidget);
    const currentName = w ? String(w.value) : null;
    if (currentName !== lastName) {
      lastName = currentName;
      syncTitle(node, cfg);
      if (cfg.dropdown) {
        refreshDropdown(node, cfg);
      }
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);

  syncOutputType(node, cfg);
  syncTitle(node, cfg);
  if (cfg.dropdown) {
    refreshDropdown(node, cfg);
  }
}

/** Walk every node in the graph and attach to any supported node not handled. */
function attachAllInGraph() {
  const graph = getGraph();
  if (!graph || !graph._nodes) {
    return;
  }
  for (const node of graph._nodes) {
    if (node && !node.__csimpleAttached && NODE_CONFIGS[node.type]) {
      attach(node, NODE_CONFIGS[node.type]);
    }
  }
}

app.registerExtension({
  name: EXTENSION_ID,

  async nodeCreated(node) {
    if (node && NODE_CONFIGS[node.type]) {
      attach(node, NODE_CONFIGS[node.type]);
    }
  },

  async loadedGraphNode(node) {
    if (node && NODE_CONFIGS[node.type]) {
      attach(node, NODE_CONFIGS[node.type]);
    }
  },

  async setup() {
    // Initial sweeps at increasing delays (graph may not be populated yet).
    setTimeout(attachAllInGraph, 0);
    setTimeout(attachAllInGraph, 128);
    setTimeout(attachAllInGraph, 512);
    // Continuously sweep so nodes created later (dragged onto the canvas) get
    // attached even if nodeCreated/loadedGraphNode don't fire on this frontend.
    setInterval(attachAllInGraph, 500);
  },
});
