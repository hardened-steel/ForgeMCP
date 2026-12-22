import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";
import { setImmediate } from "node:timers/promises";
import { JSDOM } from "jsdom";

test("Activity filters both journals and inspects resource metadata locally", async (t) => {
  const { window } = new JSDOM('<main id="admin"></main>', { url: "http://localhost/" });
  const { document } = window;
  const imports = registerHooks({
    load(url, context, next) {
      if (url.endsWith(".css")) return { format: "module", source: "", shortCircuit: true };
      return next(url, context);
    },
  });
  t.after(() => { imports.deregister(); window.close(); });
  const instance = { id: "local", connected: true };
  const snapshot = {
    instance,
    history: [
      { id: "tool", tool_name: "workspace_list", status: "running", started_at: "2026-01-01T10:01:00Z" },
    ],
    resource_history: [
      { id: "list", kind: "resource", method: "resources/list", status: "completed", started_at: "2026-01-01T10:00:00Z" },
      { id: "get", kind: "skill", method: "skills/get", status: "failed", error_code: -32602,
        uri: "skill://missing/SKILL.md", started_at: "2026-01-01T10:02:00Z" },
      { id: "read", kind: "skill", method: "resources/read", status: "completed",
        uri: "skill://example/SKILL.md", started_at: "2026-01-01T10:03:00Z" },
    ],
  };
  const responses = {
    "/api/session": {},
    "/api/instances": { instances: [instance] },
    "/api/instances/local/snapshot": snapshot,
    "/api/instances/local/elicitations": { requests: [] },
  };
  const requests = [];
  t.mock.method(globalThis, "fetch", async (path) => {
    requests.push(path);
    return Response.json(responses[path]);
  });
  const globals = {
    window, document, location: window.location,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    EventSource: class { addEventListener() {} },
  };
  for (const [name, value] of Object.entries(globals)) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, name);
    Object.defineProperty(globalThis, name, { value, configurable: true });
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, name, previous);
      else delete globalThis[name];
    });
  }
  await import("../src/admin.js");
  await setImmediate();
  const rows = () => [...document.querySelectorAll(".admin-call-name")].map((item) => item.textContent);
  const detail = () => document.querySelector(".admin-detail").textContent;
  const click = (name) => [...document.querySelectorAll("button")]
    .find((item) => item.textContent === name).click();
  assert.deepEqual(rows(), ["resources/read", "skills/get", "workspace_list", "resources/list"]);
  assert.match(detail(), /skill:\/\/example\/SKILL.md/);
  click("Skills");
  assert.deepEqual(rows(), ["resources/read", "skills/get"]);
  document.querySelectorAll(".admin-call")[1].click();
  assert.match(detail(), /-32602/);
  assert.equal(document.querySelector(".admin-detail button"), null);
  click("Resources");
  assert.deepEqual(rows(), ["resources/list"]);
  click("All");
  const filter = document.querySelector(".admin-history-filter input");
  filter.value = "EXAMPLE";
  filter.dispatchEvent(new window.Event("input"));
  assert.deepEqual(rows(), ["resources/read"]);
  assert.match(detail(), /skill:\/\/example\/SKILL.md/);
  assert.deepEqual(requests, Object.keys(responses));

  filter.value = "";
  filter.dispatchEvent(new window.Event("input"));
  snapshot.resource_history.push({
    id: "latest", kind: "resource", method: "resources/templates/list",
    status: "completed", started_at: "2026-01-01T10:04:00Z",
  });
  click("Refresh");
  await setImmediate();
  assert.equal(rows()[0], "resources/templates/list");
  assert.match(detail(), /skill:\/\/example\/SKILL.md/);
  snapshot.resource_history = snapshot.resource_history.slice(-1);
  click("Refresh");
  await setImmediate();
  assert.match(detail(), /resources\/templates\/list/);
  assert.ok(requests.every((path) => path in responses));
});
