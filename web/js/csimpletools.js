/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Two concerns, sharing one robust hook-independent runtime:
 *
 * 1. CSimpleAnyPassthrough / CSimpleSetVariable / CSimpleUpdateVariable /
 *    CSimpleGetVariable — relabel/recolour each node's OUTPUT slot to a
 *    resolved type (so wiring a STRING in shows "STRING" on the output, etc.).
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

// Per-node-type configuration.
//   watchInput  — the input whose connection drives the output type (null for
//                 Get, which derives its type from the matched Set node).
//   titlePrefix — auto-title prefix (null = no auto-title).
//   nameWidget  — the widget holding the variable name (drives title + dropdown).
//   dropdown    — this node has a variable-name dropdown to populate.
//   uniqueName  — enforce name uniqueness across Set+Update on paste/duplicate.
//   typeFromVar — output type comes from the Set/Update node whose name matches
//                 this node's selected variable (used by Get).
const NODE_CONFIGS = {
  CSimpleAnyPassthrough: { watchInput: "value", titlePrefix: null },
  CSimpleSetVariable: { watchInput: "value", titlePrefix: "Set", nameWidget: "name", uniqueName: true },
  CSimpleUpdateVariable: { watchInput: "value", titlePrefix: "Update", nameWidget: "name", uniqueName: true },
  CSimpleGetVariable: { watchInput: null, titlePrefix: "Get", nameWidget: "variable", dropdown: true, typeFromVar: true },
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
 * wildcard ("*") passthrough/variable nodes. Returns the type string (e.g.
 * "STRING") or null if nothing concrete is connected.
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

/** Find the Set/Update node whose name widget equals the given variable name. */
function findVariableSourceNode(graph, variableName) {
  if (!graph || !graph._nodes || !variableName) {
    return null;
  }
  for (const node of graph._nodes) {
    if (node && VARIABLE_SOURCE_NODES.includes(node.type)) {
      const cfg = NODE_CONFIGS[node.type];
      const w = findWidget(node, cfg.nameWidget);
      if (w && String(w.value) === variableName) {
        return node;
      }
    }
  }
  return null;
}

/** Re-sync the output slot type/label per the node's config. */
function syncOutputType(node, cfg) {
  if (!node || !node.outputs || !node.outputs.length) {
    return;
  }
  const graph = getGraph();
  if (!graph) {
    return;
  }
  let resolved = null;
  if (cfg.typeFromVar) {
    // Get: type comes from the Set/Update node that defines the chosen variable.
    const w = findWidget(node, cfg.nameWidget);
    const varName = w ? String(w.value || "") : "";
    const source = findVariableSourceNode(graph, varName);
    if (source) {
      const srcCfg = NODE_CONFIGS[source.type];
      const idx = findInput(source, srcCfg.watchInput);
      if (idx >= 0) {
        resolved = resolveInputType(graph, source, idx);
      }
    }
  } else if (cfg.watchInput) {
    const slot = findInput(node, cfg.watchInput);
    if (slot >= 0) {
      resolved = resolveInputType(graph, node, slot);
    }
  }
  const newType = resolved || "*";
  const newName = resolved || (cfg.nameWidget || "value");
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

/** Set the node title to "<prefix>_<name>" (or revert to prefix). */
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

/**
 * Convert Get's `variable` text widget into a real combo (dropdown) whose
 * options are recomputed live from the Set/Update nodes in the graph.
 * ComfyUI renders a ("STRING", {}) input as a plain text box; to get a
 * selectable dropdown we replace it with a combo widget. Idempotent.
 */
function ensureComboDropdown(node, cfg) {
  if (!cfg.dropdown || node.__csimpleComboReady) {
    return;
  }
  const existing = findWidget(node, cfg.nameWidget);
  const initialValue = existing ? String(existing.value || "") : "";
  // Remove the auto-created text widget(s) with this name so we own the slot.
  if (node.widgets) {
    node.widgets = node.widgets.filter((w) => !w || w.name !== cfg.nameWidget);
  }
  const comboOptions = {
    // live getter: recomputed every time the dropdown opens
    get values() {
      return collectVariableNames();
    },
  };
  const combo = node.addWidget(
    "combo",
    cfg.nameWidget,
    initialValue,
    () => {
      // value changed (user picked an option or typed) -> re-sync
      syncTitle(node, cfg);
      syncOutputType(node, cfg);
    },
    comboOptions
  );
  // Fresh options object (live getter preserved) + remove/re-add to force Vue
  // re-extraction of the option list (mirrors KJNodes' approach).
  combo._csimpleRefresh = () => {
    const opts = { get values() {
      return collectVariableNames();
    } };
    combo.options = opts;
    const idx = node.widgets.indexOf(combo);
    if (idx >= 0) {
      node.widgets.splice(idx, 1);
      node.widgets.splice(idx, 0, combo);
    }
  };
  node.__csimpleComboReady = true;
}

/** Collect existing variable names from sibling Set/Update nodes (excl. node). */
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

  // Get node: turn the text widget into a live combo dropdown first.
  if (cfg.dropdown) {
    ensureComboDropdown(node, cfg);
  }

  const originalOnConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
    const result = originalOnConnectionsChange
      ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
      : undefined;
    syncOutputType(this, cfg);
    return result;
  };

  // Uniqueness check on paste/clone (run after the node is in the graph).
  node._csimpleJustAdded = true;
  if (cfg.uniqueName) {
    setTimeout(() => {
      if (node._csimpleJustAdded && !app.configuringGraph) {
        validateName(node, cfg, true);
        syncTitle(node, cfg);
        node._csimpleJustAdded = false;
      }
    }, 0);
  }

  // Poll every animation frame: re-sync output type when the watched input's
  // link changes OR (for Get) when the selected variable / its source changes;
  // re-sync title when the name widget changes; refresh the dropdown options.
  // Cheap and self-stops on node removal.
  let lastLink = null;
  let lastName = null;
  let lastSourceType = null;
  const poll = () => {
    if (!node.graph) {
      return; // node removed from canvas
    }
    // link change (Set/Update/Passthrough)
    const slot = cfg.watchInput ? findInput(node, cfg.watchInput) : -1;
    const currentLink = slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
    if (currentLink !== lastLink) {
      lastLink = currentLink;
      syncOutputType(node, cfg);
    }
    // Get: also react when the resolved source-node type changes (e.g. Set's
    // input rewired) even if our own selection didn't.
    if (cfg.typeFromVar) {
      const w = findWidget(node, cfg.nameWidget);
      const varName = w ? String(w.value || "") : "";
      const source = findVariableSourceNode(getGraph(), varName);
      const srcSlot = source && NODE_CONFIGS[source.type].watchInput
        ? findInput(source, NODE_CONFIGS[source.type].watchInput) : -1;
      const srcType = (srcSlot >= 0) ? resolveInputType(getGraph(), source, srcSlot) : null;
      if (srcType !== lastSourceType) {
        lastSourceType = srcType;
        syncOutputType(node, cfg);
      }
    }
    // name widget change -> title + dropdown refresh
    const w = findWidget(node, cfg.nameWidget);
    const currentName = w ? String(w.value) : null;
    if (currentName !== lastName) {
      lastName = currentName;
      syncTitle(node, cfg);
      if (cfg.dropdown && w && w._csimpleRefresh) {
        w._csimpleRefresh();
      }
    }
    requestAnimationFrame(poll);
  };
  requestAnimationFrame(poll);

  syncOutputType(node, cfg);
  syncTitle(node, cfg);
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
