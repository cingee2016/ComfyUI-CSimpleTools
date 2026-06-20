/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Two concerns:
 *
 * 1. CSimpleAnyPassthrough — relabel/recolour its OUTPUT slot to the type wired
 *    into its `value` input (so wiring a STRING in shows "STRING" on the
 *    output, etc.). Driven by the hook-independent runtime at the bottom of
 *    this file (500ms sweep + per-frame input-link poll).
 *
 * 2. CSimpleSetNode / CSimpleGetNode — pure-frontend variable nodes
 *    registered via registerCustomNodes + LiteGraph.registerNodeType (the
 *    KJNodes pattern). They have NO Python backend. Get's getInputLink returns
 *    the matching Set's `value` input link, so during graphToPrompt ComfyUI
 *    resolves Get's output straight to whatever feeds the Set — the Set is
 *    effectively the value source and is guaranteed to run before Get's
 *    consumers. When no Set matches, Get has nothing to resolve to (output is
 *    disconnected / resolves to nothing).
 *
 *    Auto behaviour: titles become Set_<name>/Get_<name>; Get has a live
 *    variable-name dropdown built from Set nodes; Set enforces unique names
 *    (auto _0/_1 on duplicate/paste).
 */
import { app } from "/scripts/app.js";

// LiteGraph and LGraphNode are global browser objects in ComfyUI's runtime
// (KJNodes uses them this way too — no ESM import). We resolve LGraphNode at
// registerCustomNodes() time (below) rather than at module load, since the
// global may not be fully populated when this module first evaluates.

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

/** Collect all variable names defined by Set nodes in the given graph.
 *  If `filterType` is a concrete type string, only Sets whose resolved value
 *  type matches (or is wildcard) are included. */
function collectSetNames(graph, filterType) {
  const names = new Set();
  if (!graph || !graph._nodes) return names;
  for (const node of graph._nodes) {
    if (!node || node.type !== "CSimpleSetNode") continue;
    const w = findWidget(node, "name");
    if (!w || !w.value) continue;
    if (filterType && filterType !== "*") {
      // check the Set's value input type
      const idx = node.inputs ? node.inputs.findIndex((i) => i && i.name === "value") : -1;
      const setType = idx >= 0 ? resolveInputType(graph, node, idx) : null;
      // if Set type is concrete and doesn't match the filter, skip it
      if (setType && setType !== "*" && setType !== filterType) continue;
    }
    names.add(String(w.value));
  }
  return names;
}

/** Determine the concrete type of the downstream input that this Get's output is
 *  connected to (for filtering the dropdown). Returns a type string or null. */
function getDownstreamType(graph, getNode) {
  if (!graph || !getNode.outputs || !getNode.outputs[0]) return null;
  const links = getNode.outputs[0].links;
  if (!links || !links.length) return null;
  const link = graph.links[links[0]];
  if (!link) return null;
  const targetNode = graph.getNodeById(link.target_id);
  if (!targetNode || !targetNode.inputs) return null;
  const targetSlot = targetNode.inputs[link.target_slot];
  if (!targetSlot) return null;
  const t = targetSlot.type;
  console.log("[CSimpleTools] getDownstreamType: target=", targetNode.type,
    "slot=", link.target_slot, "slotType=", t);
  return t && t !== "*" ? t : null;
}

/** Find the unique Set node whose name matches AND is active (not bypassed/
 *  muted), or null. ComfyUI LiteGraph modes: ALWAYS=0, NEVER=2 (mute),
 *  BYPASS=4. Only an ALWAYS Set is a valid redirection target — a bypassed/muted
 *  Set won't run, so Get must not redirect to it. Ambiguous (duplicate) name ->
 *  null. */
function findSetNode(graph, name) {
  if (!graph || !graph._nodes || !name) return null;
  let match = null;
  for (const node of graph._nodes) {
    if (!node || node.type !== "CSimpleSetNode") continue;
    if (node.mode != null && node.mode !== 0) continue; // skip bypassed/muted
    const w = findWidget(node, "name");
    if (w && String(w.value) === name) {
      if (match !== null) return null; // duplicate name -> bail
      match = node;
    }
  }
  return match;
}

/** Existing names from sibling Set nodes (excluding `exceptNode`). */
function existingSetNames(graph, exceptNode) {
  const names = new Set();
  if (!graph || !graph._nodes) return names;
  for (const node of graph._nodes) {
    if (node === exceptNode) continue;
    if (node && node.type === "CSimpleSetNode") {
      const w = findWidget(node, "name");
      if (w && w.value) names.add(String(w.value));
    }
  }
  return names;
}

/** Resolve a concrete type from a node input slot, walking upstream through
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

/** Force a Get combo widget to re-read its dynamic options (Vue nudge). */
function refreshCombo(node, widget) {
  const opts = { get values() {
    const graph = getGraph();
    const filterType = getDownstreamType(graph, node);
    return [...collectSetNames(graph, filterType)].sort();
  } };
  widget.options = opts;
  const idx = node.widgets.indexOf(widget);
  if (idx >= 0) {
    node.widgets.splice(idx, 1);
    node.widgets.splice(idx, 0, widget);
  }
}

// ===========================================================================
// Pure-frontend variable nodes (registerCustomNodes + LiteGraph.registerNodeType)
// ===========================================================================

app.registerExtension({
  name: "CSimpleTools.Variables",
  registerCustomNodes() {
    // Resolve globals at registration time.
    const LiteGraph = globalThis.LiteGraph;
    const LGraphNode = LiteGraph && LiteGraph.LGraphNode;
    if (!LiteGraph || !LGraphNode) {
      // Not ready yet — should not happen in ComfyUI, but bail safely.
      return;
    }
    // ----- CSimpleSetNode -----
    class CSimpleSetNode extends LGraphNode {
      static title = "CSimple Set Node";
      static category = "csimpletools/variables";

      constructor() {
        super();
        this.isVirtualNode = true; // not serialized as a real executed node
        this.serialize_widgets = true;
        this.addProperty("previousName", "");

        this.addWidget("text", "name", "", () => {
          if (!this.graph || app.configuringGraph) return;
          this._validateName();
          this._syncTitle();
          this._syncGetRenames();
          this._refreshAllGetCombos();
        });
        this.addInput("value", "*");
        this.addOutput("value", "*");
        this._syncTitle(); // set initial title to "SetNode" (not static title)
      }

      /** When this Set's name changes, update every Get that still holds the
       *  old name so they follow the rename. Uses properties.previousName. */
      _syncGetRenames() {
        const w = findWidget(this, "name");
        if (!w) return;
        const newName = String(w.value || "");
        const oldName = this.properties?.previousName || "";
        if (!oldName || oldName === newName) {
          this.properties.previousName = newName;
          return;
        }
        const graph = this.graph || getGraph();
        if (graph && graph._nodes) {
          for (const n of graph._nodes) {
            if (n && n.type === "CSimpleGetNode") {
              const gw = findWidget(n, "name");
              if (gw && String(gw.value) === oldName) {
                gw.value = newName;
                if (n._syncTitle) n._syncTitle();
                if (n._syncOutputType) n._syncOutputType();
              }
            }
          }
        }
        this.properties.previousName = newName;
      }

      _syncTitle() {
        const w = findWidget(this, "name");
        const n = w ? String(w.value || "") : "";
        this.title = n ? `Set_${n}` : "SetNode";
      }

      _validateName(justAdded = false) {
        const w = findWidget(this, "name");
        if (!w || !w.value) return;
        const taken = existingSetNames(this.graph, this);
        let value = String(w.value);
        if (!taken.has(value)) return;
        const base = justAdded ? value.replace(/_\d+$/, "") : value;
        let tries = 0;
        while (taken.has(value)) {
          value = `${base}_${tries}`;
          tries++;
        }
        w.value = value;
      }

      _refreshAllGetCombos() {
        const graph = this.graph || getGraph();
        if (!graph || !graph._nodes) return;
        for (const n of graph._nodes) {
          if (n && n.type === "CSimpleGetNode") {
            const w = findWidget(n, "name");
            if (w && w._csimpleRefresh) w._csimpleRefresh();
          }
        }
      }

      onConnectionsChange(side, slot, connected, linkInfo) {
        if (app.configuringGraph) return;
        // mirror the connected input's type onto input + output slots
        if (side === LiteGraph.INPUT && linkInfo && connected) {
          const resolved = linkInfo.resolve ? linkInfo.resolve(this.graph) : null;
          const out = resolved?.subgraphInput ?? resolved?.output;
          const type = out?.type;
          if (type) {
            this.inputs[slot].type = type;
            this.inputs[slot].name = type;
            this.outputs[0].type = type;
            this.outputs[0].name = type;
          }
        } else if (side === LiteGraph.INPUT && !connected) {
          this.inputs[slot].Type = "*";
          this.inputs[slot].name = "*";
          this.outputs[0].type = "*";
          this.outputs[0].name = "*";
        }
      }

      onAdded() {
        this._justAdded = true;
        this._syncTitle(); // ensure "SetNode" title after LiteGraph adds the node
      }

      onConfigure() {
        // paste/clone: enforce uniqueness
        if (this._justAdded && this.graph && !app.configuringGraph) {
          this._validateName(true);
          this._justAdded = false;
        }
        this._justAdded = false;
        this._syncTitle();
      }

      onRemoved() {
        this._refreshAllGetCombos();
      }
    }
    LiteGraph.registerNodeType("CSimpleSetNode", CSimpleSetNode);
    CSimpleSetNode.category = "csimpletools/variables";

    // ----- CSimpleGetNode -----
    class CSimpleGetNode extends LGraphNode {
      static title = "CSimple Get Node";
      static category = "csimpletools/variables";

      constructor() {
        super();
        this.isVirtualNode = true;
        this.serialize_widgets = true;

        const node = this; // capture for the closure below
        const comboOptions = {
          get values() {
            const graph = getGraph();
            // filter by the type of the downstream input this Get feeds into
            const filterType = getDownstreamType(graph, node);
            return [...collectSetNames(graph, filterType)].sort();
          },
        };
        const widget = this.addWidget(
          "combo",
          "name",
          "",
          () => {
            if (app.configuringGraph) return;
            this._syncTitle();
            this._syncOutputType();
          },
          comboOptions
        );
        widget._csimpleRefresh = () => refreshCombo(this, widget);

        // optional default input — used as fallback when no active Set is found
        // (e.g. Set is bypassed/muted). Wire a constant here to avoid downstream
        // "required input missing" errors when Set is disabled.
        this.addInput("default", "*");
        this.addOutput("value", "*");
        this._syncTitle(); // set initial title to "GetNode" (not static title)
      }

      _syncTitle() {
        const w = findWidget(this, "name");
        const n = w ? String(w.value || "") : "";
        this.title = n ? `Get_${n}` : "GetNode";
      }

      _syncOutputType() {
        const graph = this.graph || getGraph();
        const w = findWidget(this, "name");
        const name = w ? String(w.value || "") : "";
        const setter = findSetNode(graph, name);
        let type = "*";
        let source = "none";
        // try Set first
        if (setter && setter.inputs) {
          const idx = setter.inputs.findIndex((i) => i && i.name === "value");
          if (idx >= 0) {
            const r = resolveInputType(graph, setter, idx);
            if (r) { type = r; source = "set"; }
          }
        }
        // fall back to default input's type
        if (type === "*") {
          const dIdx = this.inputs.findIndex((i) => i && i.name === "default");
          if (dIdx >= 0) {
            const r = resolveInputType(graph, this, dIdx);
            if (r) { type = r; source = "default"; }
          }
        }
        console.log("[CSimpleTools] Get", this.id, "_syncOutputType: name=", name,
          "setter=", setter ? setter.id : null, "source=", source, "type=", type,
          "current=", this.outputs[0] ? this.outputs[0].type : "?");
        const out = this.outputs[0];
        if (out.type !== type || out.name !== type) {
          out.type = type;
          out.name = type;
          out.label = type;
          if (this.setDirtyCanvas) this.setDirtyCanvas(true, true);
        }
      }

      /**
       * THE KEY MECHANISM: redirect this node's output to the matching Set's
       * `value` input link (so the Set runs first and drives the value). If no
       * active Set is found (bypassed/muted/absent), fall back to the Get's own
       * `default` input link — that way wiring a constant to `default` gives a
       * clean fallback value instead of a downstream "required input missing"
       * error. Returns null only when neither Set nor default resolves.
       */
      getInputLink(slot) {
        const graph = this.graph || getGraph();
        const w = findWidget(this, "name");
        const name = w ? String(w.value || "") : "";
        const setter = findSetNode(graph, name);
        // try Set's value input link
        if (setter && setter.inputs && setter.inputs[slot]) {
          const slotInfo = setter.inputs[slot];
          if (slotInfo && slotInfo.link != null) {
            const link = graph.links[slotInfo.link];
            if (link) return link;
          }
        }
        // fallback: Get's own `default` input link
        const defIdx = this.inputs.findIndex((i) => i && i.name === "default");
        if (defIdx >= 0 && this.inputs[defIdx] && this.inputs[defIdx].link != null) {
          const link = graph.links[this.inputs[defIdx].link];
          if (link) return link;
        }
        return null;
      }

      onConnectionsChange() {
        if (app.configuringGraph) return;
        // output connection changed -> downstream type may have changed, so
        // re-filter the dropdown and re-sync the output type.
        this._syncOutputType();
        const w = findWidget(this, "name");
        if (w && w._csimpleRefresh) w._csimpleRefresh();
      }

      /** Start a per-frame poll that re-resolves the output type and refreshes
       *  the dropdown filter whenever the resolved source type or downstream
       *  connection changes. This is more reliable than relying solely on
       *  callbacks (which may not trigger a repaint on the new Vue frontend). */
      _startTypePoll() {
        if (this.__csimplePolling) return;
        this.__csimplePolling = true;
        let lastType = "*";
        let lastDownstream = null;
        let lastName = null;
        const poll = () => {
          if (!this.graph) return; // node removed
          // re-sync output type
          this._syncOutputType();
          const currentType = this.outputs[0] ? this.outputs[0].type : "*";
          const w = findWidget(this, "name");
          const currentName = w ? String(w.value) : null;
          const graph = this.graph || getGraph();
          const currentDownstream = getDownstreamType(graph, this);
          // refresh combo when downstream type or name changed
          if (currentDownstream !== lastDownstream || currentName !== lastName) {
            lastDownstream = currentDownstream;
            lastName = currentName;
            if (w && w._csimpleRefresh) w._csimpleRefresh();
          }
          lastType = currentType;
          requestAnimationFrame(poll);
        };
        requestAnimationFrame(poll);
      }

      onAdded() {
        this._justAdded = true;
        this._syncTitle(); // ensure "GetNode" title after LiteGraph adds the node
        this._startTypePoll();
      }

      onConfigure() {
        this._justAdded = false;
        this._syncTitle();
        // defer so the graph is fully loaded before type resolution
        setTimeout(() => this._syncOutputType(), 0);
      }
    }
    LiteGraph.registerNodeType("CSimpleGetNode", CSimpleGetNode);
    CSimpleGetNode.category = "csimpletools/variables";
  },
});

// ===========================================================================
// CSimpleAnyPassthrough — dynamic output type (hook-independent runtime)
// ===========================================================================

const PASSTHROUGH_NODE = "CSimpleAnyPassthrough";
const VALUE_INPUT = "value";

function findInput(node, name) {
  if (!node.inputs) return -1;
  return node.inputs.findIndex((i) => i && i.name === name);
}

function syncPassthroughOutput(node) {
  if (!node || !node.outputs || !node.outputs.length) return;
  const graph = getGraph();
  if (!graph) return;
  const slot = findInput(node, VALUE_INPUT);
  let resolved = null;
  if (slot >= 0) resolved = resolveInputType(graph, node, slot);
  const newType = resolved || "*";
  const newName = resolved || VALUE_INPUT;
  const output = node.outputs[0];
  if (output.type === newType && output.name === newName) return;
  output.type = newType;
  output.name = newName;
  output.label = newName;
  if (node.setDirtyCanvas) node.setDirtyCanvas(true, true);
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
    const current = slot >= 0 && node.inputs[slot] ? node.inputs[slot].link : null;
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
    if (node && node.type === PASSTHROUGH_NODE) attachPassthrough(node);
  }
}

app.registerExtension({
  name: EXTENSION_ID,
  async nodeCreated(node) {
    if (node && node.type === PASSTHROUGH_NODE) attachPassthrough(node);
  },
  async loadedGraphNode(node) {
    if (node && node.type === PASSTHROUGH_NODE) attachPassthrough(node);
  },
  async setup() {
    setTimeout(attachAllPassthrough, 0);
    setTimeout(attachAllPassthrough, 128);
    setTimeout(attachAllPassthrough, 512);
    setInterval(attachAllPassthrough, 500);
  },
});
