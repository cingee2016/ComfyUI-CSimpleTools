/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Currently customises CSimpleAnyPassthrough: when a wire is connected to the
 * `value` input, the output slot is relabelled/recoloured to the resolved data
 * type (e.g. wiring a STRING in shows "STRING" as the output name and uses the
 * STRING colour). Mirrors the pattern rgthree's Any Switch uses: walk the link
 * chain through wildcard ("*") slots until a concrete type is found.
 */
import { app } from "../../scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";
const PASSTHROUGH_NODE = "CSimpleAnyPassthrough";
const VALUE_INPUT = "value";

/**
 * Resolve a concrete type from a node input slot, walking upstream through any
 * wildcard ("*") passthrough nodes. Returns the type string (e.g. "STRING",
 * "IMAGE") or null if nothing concrete is connected.
 *
 * @param {object} graph - the litegraph graph (app.graph).
 * @param {object} node - the node whose input we start from.
 * @param {number} inputSlot - index of the input slot to follow.
 * @returns {string | null}
 */
function resolveInputType(graph, node, inputSlot) {
  const input = node.inputs[inputSlot];
  if (!input || !input.link) {
    return null;
  }
  const link = graph.links[input.link];
  if (!link) {
    return null;
  }
  const originNode = graph.getNodeById(link.origin_id);
  if (!originNode) {
    return null;
  }
  const originSlot = originNode.outputs[link.origin_slot];
  if (!originSlot) {
    return null;
  }
  const t = originSlot.type;
  // Concrete type -> use it. Wildcard -> keep walking through that passthrough.
  if (t && t !== "*") {
    return t;
  }
  return resolveOutputType(graph, originNode, link.origin_slot);
}

/**
 * Resolve a concrete type from a node's output slot, walking upstream through
 * wildcard passthroughs (for the rare case where the connected node is itself a
 * wildcard-output passthrough).
 */
function resolveOutputType(graph, node, outputSlot) {
  // If this output's node has inputs that determine it (a passthrough), follow
  // the first connected input of that node.
  if (!node.inputs) {
    return null;
  }
  for (let i = 0; i < node.inputs.length; i++) {
    const input = node.inputs[i];
    if (input && input.link) {
      const t = resolveInputType(graph, node, i);
      if (t) {
        return t;
      }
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
  if (!node.outputs || !node.outputs.length) {
    return;
  }
  const graph = app.graph;
  const slot = findValueInput(node);
  let resolved = null;
  if (slot >= 0) {
    resolved = resolveInputType(graph, node, slot);
  }
  const newType = resolved || "*";
  const output = node.outputs[0];
  if (output.type === newType && output.name === (resolved || "value")) {
    return; // nothing to do
  }
  output.type = newType;
  // Show the type name (e.g. "STRING") when connected; revert to "value" when
  // disconnected or unresolved.
  output.name = resolved || "value";
  // Force the node to repaint its slots with the new type/colour.
  if (node.setDirtyCanvas) {
    node.setDirtyCanvas(true, true);
  }
}

app.registerExtension({
  name: EXTENSION_ID,

  /**
   * ComfyUI calls this for every node definition before instantiation. We hook
   * the CSimpleAnyPassthrough definition to inject connection-change handling.
   */
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== PASSTHROUGH_NODE) {
      return;
    }

    const originalOnConnectionsChange = nodeType.prototype.onConnectionsChange;
    nodeType.prototype.onConnectionsChange = function (side, slotIndex, connected, linkInfo, ioSlot) {
      const result = originalOnConnectionsChange
        ? originalOnConnectionsChange.call(this, side, slotIndex, connected, linkInfo, ioSlot)
        : undefined;
      // Re-sync after any connection change on this node.
      syncPassthroughOutput(this);
      return result;
    };

    // Sync once when the node is first created/loaded so the output reflects any
    // already-wired input.
    const originalOnAdded = nodeType.prototype.onAdded;
    nodeType.prototype.onAdded = function () {
      if (originalOnAdded) {
        originalOnAdded.call(this);
      }
      syncPassthroughOutput(this);
    };
  },

  /**
   * Also re-sync after a graph is loaded from JSON (onConfigure), since links
   * may already exist but onConnectionsChange isn't fired for them.
   */
  async onConfigure() {
    // Defer so the graph is fully populated before walking links.
    setTimeout(() => {
      const graph = app.graph;
      if (!graph) {
        return;
      }
      for (const node of graph._nodes || []) {
        if (node.type === PASSTHROUGH_NODE) {
          syncPassthroughOutput(node);
        }
      }
    }, 0);
  },

  async setup() {
    // Reserved for future frontend customisation.
  },
});
