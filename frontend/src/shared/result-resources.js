/** Only locally authored diagnostics can be shown verbatim. */
export class ResourceError extends Error {}

/** Match the exact result URI before accepting any response data. */
function decode(response, uri) {
  if (!Array.isArray(response?.contents)) throw new ResourceError("The resources/read response lacks a contents array.");
  if (!response.contents.length) throw new ResourceError("resources/read returned an empty contents array.");
  const matching = response.contents.filter((item) => item?.uri === uri);
  if (!matching.length) throw new ResourceError("No entry in resources/read matched the requested URI.");
  const json = matching.filter((item) => item.mimeType === "application/json");
  if (!json.length) {
    throw new ResourceError(matching.some((item) => item.mimeType)
      ? "The response mimeType differs from application/json."
      : "The response omitted mimeType. Expected application/json.");
  }
  const content = json.find((item) => typeof item.text === "string");
  if (!content) throw new ResourceError("The JSON entry has no text field containing a string.");
  try {
    return JSON.parse(content.text);
  } catch {
    throw new ResourceError("The resource text is not valid JSON.");
  }
}

export function validateDiff(diff, path) {
  const integer = (value) => Number.isInteger(value) && value >= 0;
  const range = (value) => value && integer(value.before_start) && value.before_start > 0
    && integer(value.before_count) && integer(value.after_start) && value.after_start > 0 && integer(value.after_count);
  if (!diff || diff.path !== path) throw new ResourceError("The diff path does not match the file in the tool result.");
  if (!Array.isArray(diff.changes) || !diff.changes.every((change) =>
    range(change) && ["replace", "insert", "delete"].includes(change.kind))) {
    throw new ResourceError("Invalid diff.changes. Expected change kinds and line ranges.");
  }
  if (!Array.isArray(diff.hunks) || !diff.hunks.every((hunk) =>
    range(hunk) && Array.isArray(hunk.lines) && hunk.lines.every((line) => {
      if (!line || typeof line.text !== "string") return false;
      let cursor = 0;
      if (line.spans !== undefined && (!Array.isArray(line.spans) || !line.spans.every((span) => {
        if (!Array.isArray(span) || span.length !== 2 || !integer(span[0]) || !integer(span[1])
          || span[0] < cursor || span[1] < span[0] || span[1] > Array.from(line.text).length) return false;
        cursor = span[1];
        return true;
      }))) return false;
      const before = integer(line.before_line) && line.before_line > 0;
      const after = integer(line.after_line) && line.after_line > 0;
      return line.kind === "context" ? before && after
        : line.kind === "added" ? line.before_line === null && after
        : line.kind === "removed" && before && line.after_line === null;
    }))) throw new ResourceError("Invalid diff.hunks. Check line ranges, line kinds and text spans.");
  return diff;
}

export async function loadResultDiff(result, read, current = () => true) {
  const data = result?.structuredContent;
  const link = data?.resources?.diff;
  if (!link || result.isError) return null;
  if (!("lines_added" in data || "replacements" in data)) {
    throw new ResourceError("The diff link requires a write or edit result with lines_added or replacements.");
  }
  const uri = resultResourceUri(link, "diff");
  if (!current()) return null;
  const diff = decode(await read({ uri }), uri);
  return current() ? validateDiff(diff, data.path) : null;
}

function resultResourceUri(link, provider) {
  if (link?.mime_type !== "application/json") {
    throw new ResourceError(`Expected resources.${provider}.mime_type to be application/json. No request sent.`);
  }
  if (typeof link.uri !== "string"
    || !new RegExp(`^forgemcp://workspace/results/[0-9a-f]{32}/${provider}\\.json$`).test(link.uri)) {
    throw new ResourceError(`Invalid resources.${provider}.uri. Expected a ForgeMCP result link ending in /${provider}.json. No request sent.`);
  }
  return link.uri;
}

export async function loadResultSkippedFiles(result, read, current = () => true) {
  const link = result?.structuredContent?.resources?.skipped_files;
  if (!link || result.isError) return null;
  const uri = resultResourceUri(link, "skipped_files");
  if (!current()) return null;
  const data = decode(await read({ uri }), uri);
  if (!Array.isArray(data?.skipped_files) || !data.skipped_files.every((path) =>
    typeof path === "string" && /^(project|storage)\//.test(path))) {
    throw new ResourceError("Invalid skipped_files. Expected a list of project/ or storage/ paths.");
  }
  if (data.skipped_files.length !== result.structuredContent.skipped_files_count) {
    throw new ResourceError("The number of paths differs from skipped_files_count in the tool result.");
  }
  return current() ? data : null;
}

export async function loadResultClangd(result, read, current = () => true) {
  const link = result?.structuredContent?.resources?.clangd;
  if (!link || result.isError) return null;
  const uri = resultResourceUri(link, "clangd");
  if (!current()) return null;
  const analysis = decode(await read({ uri }), uri);
  if (!current()) return null;
  const position = (value) => value && Number.isInteger(value.line) && value.line > 0
    && Number.isInteger(value.character) && value.character >= 0;
  const range = (value) => position(value?.start) && position(value?.end)
    && (value.end.line > value.start.line || value.end.line === value.start.line && value.end.character >= value.start.character);
  const configured = (group) => group && Array.isArray(group.configurations)
    && group.configurations.length > 0 && group.configurations.every((id) => typeof id === "string");
  if (analysis?.version !== 1) throw new ResourceError("Missing or unsupported clangd resource version. Expected version 1.");
  if (!Array.isArray(analysis.files) || !analysis.files.every((file) =>
    typeof file?.path === "string" && /^(project|storage)\//.test(file.path)
    && Array.isArray(file.diagnostics) && file.diagnostics.every((group) => configured(group) && group.path === file.path
      && Array.isArray(group.diagnostics) && group.diagnostics.every((item) => range(item?.range) && typeof item.message === "string"))
    && Array.isArray(file.highlighting) && file.highlighting.every((group) => configured(group) && group.path === file.path
      && Array.isArray(group.spans) && group.spans.every((item) => range(item?.range) && typeof item.kind === "string"
        && Array.isArray(item.modifiers) && item.modifiers.every((modifier) => typeof modifier === "string"))))) {
    throw new ResourceError("Invalid clangd.files. Check file paths, diagnostic ranges and highlighting spans.");
  }
  return analysis;
}
