/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Two concerns, sharing one robust hook-independent runtime:
 *
 * 1. CSimpleAnyPassthrough / CSimpleSetVariable / CSimpleGetVariable —
 *    relabel/recolour each node's OUTPUT slot to a resolved type (so wiring a
 *    STRING in shows "STRING" on the output, etc.).
 * 2. Variable-node extras: auto title ("Set_xxx"/"Get_xxx"), a live dropdown on
 *    Get listing every Set variable name, auto-renaming (Set) on duplicate to
 *    keep variable names unique, and — crucially — making Get a graph
 *    redirection so its output resolves to the matching Set's value.
 *
 * Get redirection (the key mechanism): ComfyUI only guarantees node ordering via
 * wired edges, and the value must come from the Set. So Get overrides
 * getInputLink to return the matching Set's `value` output link. That makes the
 * Set a real ancestor of Get (forcing it to run first) and drives the value —
 * without the user having to draw a wire. When no Set matches (bypassed/muted),
 * getInputLink returns null and the backend Get.get() runs, returning None.
 *
 * Why the hook-independent runtime: on the new Vue frontend the per-node hooks
 * (nodeCreated / loadedGraphNode / onConnectionsChange) are not reliably fired
 * for freshly-created nodes. So we run a low-frequency (500ms) sweep that
 * attaches to any relevant node (idempotent), and each attached node polls its
 * watched input's link id + its name-widget value every animation frame and
 * re-syncs on change.
 */
import { app } from "/scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";

// Per-node-type configuration.
//   watchInput  — input whose connection drives the output type (null for Get,
//                 which derives type from the matched Set).
//   titlePrefix — auto-title prefix (null = no auto-title).
//   nameWidget  — the widget holding the variable name (drives title + dropdown).
//   dropdown    — this node has a variable-name dropdown to populate.
//   uniqueName  — enforce name uniqueness across Set nodes on paste/duplicate.
//   redirect    — this node redirects its output to the matched Set node.
const NODE_CONFIGS = {
  CSimpleAnyPassthrough: { watchInput: "value", titlePrefix: null },
  CSimpleSetVariable: { watchInput: "value", titlePrefix: "Set", nameWidget: "name", uniqueName: true },
  CSimpleGetVariable: { watchInput: null, titlePrefix: "Get", nameWidget: "variable", dropdown: true, redirect: true },
};

const SET_NODE = "CSimpleSetVariable";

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

/** Find the unique Set node whose name widget equals the given variable name.
 *  Returns null if none matches (multiple is treated as none — names are
 *  supposed to be unique). */
function findSetNode(graph, variableName) {
  if (!graph || !graph._nodes || !variableName) {
    return null;
  }
  let match = null;
  for (const node of graph._nodes) {
    if (node && node.type === SET_NODE) {
      const w = findWidget(node, "name");
      if (w && String(w.value) === variableName) {
        if (match !== null) {
          // duplicate name -> ambiguous, bail (frontend should prevent this)
          return null;
        }
        match = node;
      }
    }
  }
  return match;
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
  if (cfg.redirect) {
    // Get: type comes from the matched Set node's value input.
    const w = findWidget(node, cfg.nameWidget);
    const varName = w ? String(w.value || "") : "";
    const setNode = findSetNode(graph, varName);
    if (setNode) {
      const idx = findInput(setNode, "value");
      if (idx >= 0) {
        resolved = resolveInputType(graph, setNode, idx);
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

/** Collect all variable names defined by Set nodes in the graph. */
function collectVariableNames() {
  const graph = getGraph();
  if (!graph || !graph._nodes) {
    return [];
  }
  const names = new Set();
  for (const node of graph._nodes) {
    if (node && node.type === SET_NODE) {
      const w = findWidget(node, "name");
      if (w && w.value) {
        names.add(String(w.value));
      }
    }
  }
  return [...names].sort();
}

/**
 * Convert Get's `variable` text widget into a real combo (dropdown) whose
 * options are recomputed live from the Set nodes in the graph. Idempotent.
 */
function ensureComboDropdown(node, cfg) {
  if (!cfg.dropdown || node.__csimpleComboReady) {
    return;
  }
  const existing = findWidget(node, cfg.nameWidget);
  const initialValue = existing ? String(existing.value || "") : "";
  if (node.widgets) {
    node.widgets = node.widgets.filter((w) => !w || w.name !== cfg.nameWidget);
  }
  const comboOptions = {
    get values() {
      return collectVariableNames();
    },
  };
  const combo = node.addWidget(
    "combo",
    cfg.nameWidget,
    initialValue,
    () => {
      syncTitle(node, cfg);
      syncOutputType(node, cfg);
    },
    comboOptions
  );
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

/** Collect existing variable names from sibling Set nodes (excl. node). */
function existingNames(graph, exceptNode) {
  const names = new Set();
  if (!graph || !graph._nodes) {
    return names;
  }
  for (const node of graph._nodes) {
    if (node === exceptNode) {
      continue;
    }
    if (node && node.type === SET_NODE) {
      const w = findWidget(node, "name");
      if (w && w.value) {
        names.add(String(w.value));
      }
    }
  }
  return names;
}

/**
 * Enforce a unique variable name on the node, appending _0, _1, ... on clash.
 * Strips a trailing _N first only when the node was just added (paste/clone),
 * to avoid FOO_0_1_2 snowball.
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

/**
 * Install the getInputLink redirection on a Get node. When ComfyUI asks for the
 * link feeding a downstream node from this Get's output, return the matching
 * Set's `value` input link instead. That makes the Set an ancestor of every Get
 * consumer -> Set runs first + its value flows through.
 */
function installRedirection(node) {
  if (node.__csimpleRedirectInstalled) {
    return;
  }
  node.__csimpleRedirectInstalled = true;
  node.getInputLink = function (slot) {
    const graph = this.graph || getGraph();
    const w = findWidget(this, "variable");
    const varName = w ? String(w.value || "") : "";
    const setter = findSetNode(graph, varName);
    if (!setter || !setter.inputs || !setter.inputs[slot]) {
      return null;
    }
    const slotInfo = setter.inputs[slot];
    if (!slotInfo || slotInfo.link == null) {
      return null;
    }
    const link = graph.links[slotInfo.link];
    return link || null;
  };
}

/** Attach all behaviour to a node instance (idempotent). */
function attach(node, cfg) {
  if (!node || node.__csimpleAttached) {
    return;
  }
  node.__csimpleAttached = true;

  // isVirtualNode on the SET node marks it as a pure frontend source so ComfyUI
  // does not serialize it as a separately-executed node; its value reaches
  // consumers only via Get's getInputLink redirection (KJNodes does the same on
  // its SetNode). The Get node is NOT virtual: when its redirection can't
  // resolve a Set, ComfyUI keeps it in the prompt and its backend get() runs,
  // returning None — which is the requested "missing Set" behaviour.
  if (node.type === SET_NODE) {
    node.isVirtualNode = true;
  }

  if (cfg.dropdown) {
    ensureComboDropdown(node, cfg);
  }
  if (cfg.redirect) {
    installRedirection(node);
  }

  const originalOnConnectionsChange = node.onConnectionsChange;
  node.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
    const result = originalOnConnectionsChange
      ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
      : undefined;
    syncOutputType(this, cfg);
    return result;
  };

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

  // Poll every animation frame: re-sync on input-link or name change.
  let lastLink = null;
  let lastName = null;
  let lastSrcType = null;
  const poll = () => {
    if (!node.graph) {
      return; // node removed
    }
    const slot = cfg.watchInput ? findInput(node, cfg.watchInput) : -1;
    const currentLink = slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
    if (currentLink !== lastLink) {
      lastLink = currentLink;
      syncOutputType(node, cfg);
    }
    if (cfg.redirect) {
      const w = findWidget(node, cfg.nameWidget);
      const varName = w ? String(w.value || "") : "";
      const setNode = findSetNode(getGraph(), varName);
      const setSlot = setNode ? findInput(setNode, "value") : -1;
      const srcType = setSlot >= 0 ? resolveInputType(getGraph(), setNode, setSlot) : null;
      if (srcType !== lastSrcType) {
        lastSrcType = srcType;
        syncOutputType(node, cfg);
      }
    }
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
    setTimeout(attachAllInGraph, 0);
    setTimeout(attachAllInGraph, 128);
    setTimeout(attachAllInGraph, 512);
    setInterval(attachAllInGraph, 500);
  },
});
