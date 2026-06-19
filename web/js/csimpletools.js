/**
 * ComfyUI-CSimpleTools frontend extension.
 *
 * Skeleton only: registers the extension so ComfyUI loads it without warnings.
 * Add custom widgets, node rendering hooks, or settings UI here as the plugin
 * grows.
 */
import { app } from "../../scripts/app.js";

const EXTENSION_ID = "comfyui.csimpletools";

app.registerExtension({
    name: EXTENSION_ID,
    async setup() {
        // Future frontend customisation (widgets, settings, etc.) goes here.
    },
});
