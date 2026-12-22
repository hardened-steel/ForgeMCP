/** Describe MCP failures without displaying host messages, payloads or stack traces. */
export function hostFailure(method, error) {
  const code = Number.isSafeInteger(error?.code) && !(error instanceof DOMException) ? error.code : undefined;
  const request = code === undefined ? method : `${method} (MCP ${code})`;
  if (error?.name === "ZodError") {
    const field = error.issues?.[0]?.path?.[0];
    if (field === "contents") return `${request} returned invalid contents. Expected an array of MCP resource entries.`;
    if (field === "hostCapabilities") return `${request} returned missing or invalid hostCapabilities.`;
    return `${request} returned a response that failed MCP schema validation.`;
  }
  const message = typeof error?.message === "string" ? error.message.slice(0, 512) : "";
  if (method === "resources/read" && (code === -32002 || /does not exist in this server session|resource not found/i.test(message))) {
    return `${request} could not find this snapshot. Only the original running server retains it.`;
  }
  if (code === -32601 || /method not found|unsupported method|not implemented|not supported/i.test(message)) {
    return `${request} is unsupported by the receiving endpoint.`;
  }
  if (code === -32001 || error?.name === "TimeoutError" || /timed out|timeout/i.test(message)) {
    return `${request} timed out waiting for a response.`;
  }
  if (/IPC not available/i.test(message)) return `${request} failed because the host reported unavailable IPC.`;
  if (error?.name === "NotAllowedError" || /denied|forbidden|unauthorized|not allowed/i.test(message)) {
    return `${request} was denied. Check the host's MCP permissions.`;
  }
  if (/not connected|connection closed|disconnected/i.test(message)) return `${request} failed because the connection is unavailable.`;
  if (code === -32602) return `${request} rejected the request parameters.`;
  if (code === -32603) return `${request} reported an internal error in the host or server.`;
  if (code === -32700) return `${request} reported a JSON-RPC parse error.`;
  if (code === -32600) return `${request} was rejected as an invalid JSON-RPC request.`;
  return `${request} failed. Check the host's MCP logs for this request.`;
}

export const missingResult = "No structured result was provided. The widget needs structuredContent or a complete JSON object to recover resource links.";
