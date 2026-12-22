import { App, PostMessageTransport, applyDocumentTheme, applyHostFonts, applyHostStyleVariables } from "@modelcontextprotocol/ext-apps";
import { createResultView } from "./result-view.js";
import { loadResultClangd, loadResultDiff, loadResultSkippedFiles, ResourceError } from "./result-resources.js";
import { hostFailure } from "./host-diagnostics.js";
import { restoreStructuredContent } from "./tool-result.js";
import "./widget.css";

/** Lifecycle bridge and immutable result-resource loading; never calls tools. */
export async function connectWidget({ toolName, describe, renderValue }) {
  const root = document.getElementById("widget");
  const app = new App({ name: `ForgeMCP ${toolName}`, version: "0.2.0" });
  const view = createResultView(root, {
    toolName, renderValue,
    describe: (data, resources) => describe(data, resources, app.getHostContext()?.toolInfo?.tool?.name ?? toolName),
  });
  let generation = 0;
  const invalidate = (handler) => () => { generation++; handler(); };
  const read = async (params) => {
    try {
      return await app.readServerResource(params);
    } catch (error) {
      // Some hosts forward reads even when they omit the capability.
      const support = app.getHostCapabilities()?.serverResources ? "advertised" : "did not advertise";
      throw new ResourceError(`${hostFailure("resources/read", error)} The host ${support} serverResources.`);
    }
  };
  const contextChanged = (context) => {
    if (!context) return;
    if (context.theme) applyDocumentTheme(context.theme);
    if (context.styles?.variables) applyHostStyleVariables(context.styles.variables);
    if (context.styles?.css?.fonts) applyHostFonts(context.styles.css.fonts);
    if (context.safeAreaInsets) {
      for (const side of ["top", "right", "bottom", "left"]) {
        const value = context.safeAreaInsets[side] ?? 0;
        root.style.setProperty(`--fm-safe-${side}`, `${Math.max(0, value)}px`);
      }
    }
  };
  app.addEventListener("toolinput", invalidate(view.pending));
  app.addEventListener("toolinputpartial", invalidate(view.pending));
  app.addEventListener("toolresult", async (message) => {
    const result = restoreStructuredContent(message);
    const current = ++generation;
    view.receive(result);
    const data = result?.structuredContent;
    if (!data || result.isError || data.action === "moved") return;
    await Promise.all([
      ["diff", loadResultDiff], ["clangd", loadResultClangd],
      ["skipped_files", loadResultSkippedFiles],
    ].map(async ([name, load]) => {
      const linked = Object.hasOwn(data.resources ?? {}, name);
      if (!linked && !(name === "skipped_files" && data.skipped_files_count > 0)) return;
      let resource;
      try {
        if (!data.resources?.[name]) throw new ResourceError(`Missing or empty resources.${name} link. No request sent.`);
        resource = await load(result, read, () => current === generation);
      } catch (error) {
        const reason = error instanceof ResourceError ? error.message : "The widget failed while processing this resource.";
        if (current === generation) view.setResource(name, { error: reason });
        return;
      }
      if (current === generation) view.setResource(name, { value: resource });
    }));
  });
  app.addEventListener("toolcancelled", invalidate(view.cancelled));
  app.addEventListener("hostcontextchanged", contextChanged);
  app.onteardown = async () => { generation++; view.dispose(); return {}; };
  try {
    await app.connect(new PostMessageTransport());
  } catch (error) {
    view.unavailable(hostFailure("ui/initialize", error));
    return;
  }
  contextChanged(app.getHostContext());
}
