import { element as el, fillOnOpen } from "./admin-dom.js";

const kinds = { build: "Build", configure: "Configure", ctest: "CTest", run_test: "Test", clangd: "clangd" };
const runners = { gnu_make: "GNU Make", ninja: "Ninja", msbuild: "MSBuild" };
const bases = { job_commit: "Job commit", cgroup_charge: "cgroup memory", estimated_rss: "Est. RSS" };
const reasons = {
  start: "Build started", pressure: "Memory pressure", critical: "Critical pressure",
  waiting: "Waiting work", recovery: "Budget recovered", returned: "Slots returned",
};
const missing = "—";

/** Keep unavailable readings distinct from measured zeroes. */
function bytes(value) {
  if (value === "unlimited") return "Unlimited";
  if (!Number.isFinite(value)) return missing;
  const index = Math.min(4, Math.floor(Math.log2(Math.max(1, value)) / 10));
  const size = value / 1024 ** index;
  return `${Number(size.toFixed(index && size < 100 ? 2 : 0))} ${["B", "KiB", "MiB", "GiB", "TiB"][index]}`;
}

function duration(seconds) {
  if (!Number.isFinite(seconds)) return missing;
  if (seconds < 60) return `${Number(seconds.toFixed(2))}s`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}m ${Math.floor(seconds % 60)}s`;
}

function label(text) {
  return String(text ?? missing).replaceAll("_", " ");
}

function detail(key, title, className = "") {
  const summary = el("summary", "", title);
  summary.dataset.monitorKey = `resource-${key}`;
  return el("details", className, null, [summary]);
}

function facts(entries) {
  const list = el("dl", "rm-facts");
  for (const [name, value] of entries) {
    list.append(el("dt", "", name), el("dd", "", value));
  }
  return list;
}

/** Present the headroom used for admission alongside actual host counters. */
function overview(state) {
  const { host, policy, analysis } = state;
  const manage = state.mode === "manage";
  const sessions = state.active.filter((item) => item.kind === "clangd").length;
  const workers = policy?.max_total_workers;
  const header = el("div", "rm-heading", null, [
    el("h3", "", "Resource monitor"),
    el("span", "rm-platform", `${manage ? "Managed" : "Observe only"} · ${label(state.platform)}`),
  ]);
  const pressure = el("span", "rm-pressure", `${label(state.pressure)} pressure`);
  pressure.dataset.pressure = state.pressure;
  header.append(pressure);

  const stats = el("div", "rm-metrics");
  function metric(name, value, note, ratio) {
    const cell = el("div", "rm-metric", null, [
      el("span", "rm-muted", name), el("strong", "", value), el("span", "rm-muted", note),
    ]);
    if (Number.isFinite(ratio)) {
      const meter = el("div", "rm-meter", null, [el("span")]);
      meter.firstChild.style.width = `${Math.max(0, Math.min(100, 100 * ratio))}%`;
      cell.append(meter);
    }
    stats.append(cell);
  }
  const total = host?.total_bytes;
  const available = host?.available_bytes;
  metric("Available RAM", bytes(available), `${bytes(total)} installed`,
    Number.isFinite(available) && total ? available / total : null);
  if (manage) {
    metric("Admission headroom", bytes(state.headroom_bytes), `${bytes(state.reserved_bytes)} reserved for growth`,
      total && Number.isFinite(state.headroom_bytes) ? state.headroom_bytes / total : null);
    metric("Worker slots", workers ? `${workers - state.available_workers} / ${workers}` : missing,
      `${state.available_workers} available`, workers ? 1 - state.available_workers / workers : null);
    metric("clangd sessions", `${sessions} / ${analysis.max_resident}`,
      `Keep up to ${analysis.keep_idle} idle`, sessions / analysis.max_resident);
  } else {
    metric("Server memory", bytes(host?.server_rss_bytes), "Resident memory");
    metric("Active builds", state.active.filter((item) => item.kind === "build").length, "Native scheduling");
    metric("clangd sessions", sessions, "Eager startup");
  }

  const limits = detail("host", manage ? "Budget and host limits" : "Host measurements", "rm-aux");
  const entries = [["Server RSS", bytes(host?.server_rss_bytes)]];
  if (manage && policy) entries.push(
    ["RAM reserve", bytes(policy.reserve_bytes)],
    ["Recovery margin", bytes(policy.recovery_margin_bytes)],
    ["Recovery interval", duration(policy.recovery_seconds)],
    ["Admission timeout", duration(policy.wait_seconds)],
    ["clangd idle timeout", duration(analysis.idle_seconds)],
  );
  const native = host?.native;
  if (state.platform === "windows") {
    entries.push(["System commit", `${bytes(native?.commit_used_bytes)} / ${bytes(native?.commit_limit_bytes)}`],
      ["Parent job headroom", bytes(native?.parent_job_headroom_bytes)]);
    if (manage && policy) entries.push(["Commit reserve", bytes(policy.commit_reserve_bytes)]);
  } else if (state.platform === "linux") {
    entries.push(["cgroup max headroom", bytes(native?.memory_max_headroom_bytes)],
      ["cgroup high headroom", bytes(native?.memory_high_headroom_bytes)],
      ["Swap headroom", bytes(native?.swap_headroom_bytes)]);
  }
  if (policy) entries.push(["Sampling interval", duration(policy.sample_seconds)]);
  limits.append(facts(entries));
  return el("section", "rm-overview", null, [header, stats, limits]);
}

/** Associate operator values with the corresponding native readback, even for partial policies. */
function controlsFor(state, work) {
  const rule = state.policy?.work.find((entry) => entry.kind === work.kind);
  const requested = rule?.[state.platform];
  const limits = work.enforcement?.effective ?? requested ?? {};
  const required = rule?.[`required_${state.platform}`] ?? [];
  const controls = new Map((work.enforcement?.results ?? []).map((result) => [result.control, result]));
  function add(control, name, raw, format = String) {
    if (raw == null) return;
    const entry = controls.get(control) ?? { control, state: "unverified" };
    controls.set(control, { ...entry, name, value: format(raw), required: required.includes(control) });
  }
  add("job_commit", "Job commit limit", limits.job_commit_bytes, bytes);
  add("process_commit", "Per-process commit", limits.process_commit_bytes, bytes);
  add("memory_max", "Memory maximum", limits.memory_max_bytes, bytes);
  add("memory_high", "Memory high", limits.memory_high_bytes, bytes);
  add("swap_max", "Swap maximum", limits.swap_max_bytes, bytes);
  add("memory_reclaim", "Idle reclaim request", limits.idle_reclaim_bytes, bytes);
  add("active_processes", "Process limit", limits.active_processes);
  add("pids_max", "Task limit", limits.pids_max);
  add("oom_group", "Group OOM kill", limits.oom_group, (on) => on ? "On" : "Off");
  add("power_throttling", "EcoQoS", limits.eco_qos, (on) => on ? "On" : "Off");
  add("cpu_priority", "Priority", limits.priority, label);
  add("cpu_priority", "Nice", limits.nice);
  add("cpu_affinity", "CPU mask", limits.affinity_mask, (mask) => `0x${mask.toString(16)}`);
  add("cpu_affinity", "CPU set", limits.cpus, (cpus) => cpus.join(", "));
  add("cpu_cap", "CPU rate", limits.cpu?.rate, (value) => `${value / 100}%`);
  add("cpu_range", "CPU range", limits.cpu?.maximum, (value) => `${limits.cpu.minimum / 100}–${value / 100}%`);
  add("cpu_weight", "CPU weight", limits.cpu?.weight ?? limits.cpu_weight);
  add("cpu_cap", "CPU quota", limits.cpu_quota_us, (quota) => `${quota} / ${limits.cpu_period_us} µs`);
  add("io_weight", "I/O weight", limits.io_weight);
  add("commit_notification", "Commit alert", limits.notify_commit_bytes, bytes);
  if (limits.notify_read_bytes != null || limits.notify_write_bytes != null) {
    add("io_notification", "I/O alerts", `Read ${bytes(limits.notify_read_bytes)} · Write ${bytes(limits.notify_write_bytes)}`);
  }
  if (limits.devices?.length) {
    add("io_max", "Device I/O limits", limits.devices, (devices) => devices.map((device) =>
      `${device.major}:${device.minor} · ${Object.entries(device).filter(([name, value]) =>
        !["major", "minor"].includes(name) && value != null).map(([name, value]) =>
          `${label(name)} ${value}`).join(", ")}`).join(" / "));
  }
  return controls;
}

/** Show limits that were actually applied separately from skipped or denied settings. */
function processDetails(state, work, controls) {
  const panel = el("div", "rm-detail");
  const usage = work.usage;
  const plan = work.plan;
  const entries = [
    ["Accounting", bases[usage?.basis] ?? missing],
    ["Coverage", label(work.enforcement?.coverage)],
    ["Time elapsed", duration(work.elapsed_seconds)],
    ["Processes", usage?.processes ?? missing],
  ];
  if (state.mode === "manage") entries.push(["Reserved growth", bytes(work.remaining_reservation_bytes)]);
  if (usage?.cpu_seconds != null) entries.push(["CPU time", duration(usage.cpu_seconds)]);
  if (usage?.oom_kills != null) entries.push(["OOM kills", usage.oom_kills]);
  if (usage?.signaled_controls?.length) entries.push(["Alerts", usage.signaled_controls.map(label).join(", ")]);
  if (work.kind === "build" || work.kind === "ctest") {
    entries.push(["Requested parallelism", work.requested_parallel ?? "Automatic"]);
    if (plan.strategy === "jobserver" || plan.strategy === "fixed") {
      entries.push(["Initial workers", plan.initial_workers], ["Worker ceiling", plan.ceiling]);
    }
    if (plan.reason) entries.push(["Scheduling fallback", label(plan.reason)]);
  }
  panel.append(facts(entries));
  if (usage?.partial) panel.append(el("p", "rm-muted", "Partial accounting. RSS estimates can count shared pages more than once."));
  if (state.mode !== "manage") {
    panel.append(el("p", "rm-muted", "Observation only. ForgeMCP does not set worker or memory limits."));
    return panel;
  }
  const list = el("div", "rm-controls");
  for (const item of controls.values()) {
    const row = el("div", "rm-control", null, [
      el("span", "", item.name ?? label(item.control)),
      el("strong", "", item.value ?? label(item.scope)),
      el("span", "", [label(item.state), item.required ? "required" : null, item.reason && label(item.reason)].filter(Boolean).join(" · ")),
    ]);
    row.dataset.applied = String(item.state === "applied");
    list.append(row);
  }
  panel.append(el("h4", "", "Native controls"));
  if (list.childElementCount) panel.append(list);
  else panel.append(el("p", "rm-muted", "No native controls verified for this process."));
  if ([...controls.values()].some((item) => item.state !== "applied")) {
    panel.append(el("p", "rm-muted", "For controls without confirmation, the value shown is the operator request."));
  }
  return panel;
}

/** Draw a zero-based step chart using server event times, never the number of browser refreshes. */
function slotChart(changes, elapsed, ceiling) {
  const start = changes[0].elapsed_seconds;
  const end = Math.max(elapsed ?? 0, changes.at(-1).elapsed_seconds, start + .01);
  const x = (time) => 600 * (time - start) / (end - start);
  const y = (count) => 100 - 100 * count / ceiling;
  const ns = "http://www.w3.org/2000/svg";
  const plot = document.createElementNS(ns, "svg");
  plot.setAttribute("viewBox", "0 0 600 100");
  plot.setAttribute("preserveAspectRatio", "none");
  plot.setAttribute("aria-hidden", "true");
  function path(style, d) {
    const node = document.createElementNS(ns, "path");
    node.setAttribute("class", style);
    node.setAttribute("d", d);
    node.setAttribute("vector-effect", "non-scaling-stroke");
    plot.append(node);
  }
  function steps(field) {
    let line = `M0 ${y(changes[0][field])}`;
    for (const change of changes.slice(1)) line += ` H${x(change.elapsed_seconds)} V${y(change[field])}`;
    return line + " H600";
  }
  path("rm-gridline", "M0 0 H600 M0 50 H600 M0 100 H600");
  path("rm-area", steps("issued") + " V100 H0 Z");
  path("rm-issued", steps("issued"));
  const pending = changes.some((change) => change.target !== change.issued);
  if (pending) path("rm-target", steps("target"));
  const figure = el("figure", "rm-figure");
  const legend = el("figcaption", "", null, [el("span", "rm-line-label", "Issued slots")]);
  if (pending) legend.append(el("span", "rm-line-label rm-dashed", "Target"));
  if (start > 0) legend.append(el("span", "rm-muted", `Latest ${changes.length} changes`));
  const times = el("div", "rm-axis", null, [start, (start + end) / 2, end].map((s) => el("span", "", duration(s))));
  figure.append(legend, el("div", "rm-plot", null, [
    el("div", "rm-scale", null, [el("span", "", ceiling), el("span", "", "0")]), plot,
  ]), times);
  return figure;
}

/** Preserve a readable numeric alternative to the graph, including pending reductions. */
function transitions(changes, key) {
  const log = el("div", "rm-log");
  const rows = [...changes].reverse().map((change) => el("div", "rm-event", null, [
    el("span", "rm-muted", duration(change.elapsed_seconds)),
    el("span", "", reasons[change.reason] ?? label(change.reason)),
    el("strong", "", change.issued),
    el("span", "", change.target),
  ]));
  log.append(el("div", "rm-event rm-muted", null, [
    el("span", "", "Elapsed"), el("span", "", "Change"), el("span", "", "Issued"), el("span", "", "Target"),
  ]), ...rows.slice(0, 3));
  if (rows.length > 3) {
    const more = detail(`changes-${key}`, `Earlier changes (${rows.length - 3})`);
    more.append(...rows.slice(3));
    log.append(more);
  }
  return log;
}

function buildTimeline(work, recent) {
  const { plan, slots, slot_changes: changes } = work;
  const box = el("section", "rm-timeline");
  const title = recent ? "Last build parallelism" : "Build parallelism";
  const name = [work.key, runners[work.runner], `#${work.process_id}`].filter(Boolean).join(" · ");
  box.append(el("div", "rm-heading", null, [el("h4", "", title), el("span", "rm-muted", name)]));
  const failure = work.last_resize_failure;
  if (failure) {
    const code = failure.native_code == null ? "" : ` (OS code ${failure.native_code})`;
    box.append(el("p", "rm-resize-failure",
      `Last jobserver resize failure at ${duration(failure.elapsed_seconds)} · ` +
      `Target ${failure.target} · ${label(failure.reason)}${code}`));
  }
  if (slots && changes?.length) {
    box.append(el("div", "rm-chart", null, [
      slotChart(changes, work.elapsed_seconds, plan.ceiling),
      transitions(changes, work.process_id),
    ]));
    box.append(el("p", "rm-muted", `Ceiling ${plan.ceiling} · Issued slots include the builder. Actual concurrency can be lower. A reduced target takes effect as workers return slots.`));
  } else if (plan.strategy === "fixed") {
    box.append(el("p", "rm-muted", `Fixed at ${plan.initial_workers} workers for this build. The count is set at launch.`));
  } else {
    box.append(el("p", "rm-muted", "Native scheduling. No jobserver history is available."));
  }
  return box;
}

function workerCount(work) {
  const { plan, slots } = work;
  if (slots) return [`${slots.issued} / ${plan.ceiling}`, `Target ${slots.target} · jobserver`];
  if (plan.strategy === "fixed") return [`${plan.initial_workers}`, "Fixed at launch"];
  if (plan.strategy === "clangd") return [`-j=${plan.initial_workers}`, "clangd threads"];
  if (plan.strategy === "single") return [missing, "Single tree"];
  if (work.requested_parallel != null) return [`${work.requested_parallel}`, "Requested"];
  return [missing, plan.reason === "conflicting_flags" ? "External pool" : "Unmanaged"];
}

/** Use the verified tree cap for comparisons. Per-process limits and alerts are distinct. */
function memoryLimit(state, controls) {
  if (state.mode !== "manage") return [missing, "Observe only"];
  const cap = controls.get(state.platform === "windows" ? "job_commit" : "memory_max");
  const high = controls.get("memory_high");
  if (cap?.state === "applied") {
    const note = high?.state === "applied" ? `High ${high.value}` : "Hard limit";
    return [cap.value, note];
  }
  if (high?.state === "applied") return [high.value, "High watermark"];
  if (cap || high) return ["Unverified", "Check controls"];
  return ["None set", "No local cap"];
}

function cell(title, value, note) {
  const item = el("span", "rm-cell", null, [el("strong", "", value), el("span", "rm-muted", note)]);
  item.dataset.column = title;
  return item;
}

function processRow(state, work, status, { recent, featured, expanded }) {
  const controls = controlsFor(state, work);
  const { usage, process_id: id } = work;
  const row = detail(`work-${id}`, "", "rm-row");
  const summary = row.firstElementChild;
  const kind = el("span", "rm-kind", kinds[work.kind] ?? work.kind);
  kind.dataset.kind = work.kind;
  const pid = status?.pid == null ? "" : ` · PID ${status.pid}`;
  const identity = el("span", "rm-identity", null, [
    kind, cell("Process", work.key || `Process #${id}`, `#${id}${pid}`),
  ]);
  const basis = bases[usage?.basis] ?? "Awaiting sample";
  const [limit, limitNote] = memoryLimit(state, controls);
  const [workers, strategy] = workerCount(work);
  const outcome = typeof status?.current_status === "number"
    ? `Exit ${status.current_status}` : label(status?.current_status);
  summary.append(identity,
    recent ? cell("Duration", duration(work.elapsed_seconds), outcome)
      : cell("Current", bytes(usage?.current_bytes), basis),
    cell("Peak", bytes(usage?.peak_bytes), recent ? basis : "Peak memory"),
    cell("Tree limit", limit, limitNote),
    cell("Workers", workers, strategy),
    el("span", "rm-chevron"),
  );
  fillOnOpen(row, () => {
    const panel = processDetails(state, work, controls);
    if (work.kind === "build" && !featured.includes(work)) panel.prepend(buildTimeline(work, false));
    return panel;
  }, expanded);
  return row;
}

function processList(state, processes, work, options) {
  const list = el("div", "rm-list");
  list.append(el("div", "rm-columns rm-muted", null,
    ["Operation", options.recent ? "Duration" : "Current", "Peak", "Tree limit", "Workers"].map((name) => el("span", "", name))));
  for (const item of work) {
    list.append(processRow(state, item, processes.get(item.process_id), options));
  }
  return list;
}

/** Render only the selected runtime's supplied snapshot, without additional tool or API calls. */
export function resourceMonitor(supplied, expanded) {
  const state = supplied.resources;
  const monitor = el("section", "admin-card rm-monitor");
  if (!state || state.mode === "off") {
    monitor.append(el("h3", "", "Resource monitoring is off"), el("p", "rm-muted", null, [
      "Restart this server with ", el("code", "", "--resource-mode observe"), " for measurements or ",
      el("code", "", "--resource-mode manage"), " to share a budget across CMake and clangd.",
    ]));
    return monitor;
  }
  const processes = new Map((supplied.processes?.processes ?? []).map(({ summary, status }) => [summary.process_id, status]));
  const recent = [...state.recent].reverse();
  const builds = state.active.filter((work) => work.kind === "build");
  const featured = builds.length ? builds : recent.filter((work) => work.kind === "build").slice(0, 1);
  monitor.append(overview(state));
  if (state.pressure === "unknown") {
    monitor.append(el("p", "rm-muted", "Host data is stale or unavailable. Memory readings may be out of date."));
  }
  const header = el("div", "rm-heading rm-running", null, [
    el("h4", "", `Active operations (${state.active.length})`),
    el("span", "rm-muted", "Expand a row for limits and accounting"),
  ]);
  monitor.append(header);
  if (state.active.length) monitor.append(processList(state, processes, state.active, { featured, expanded }));
  else monitor.append(el("p", "rm-empty rm-muted", "No tracked builds, tests or language servers are running."));
  for (const build of featured) monitor.append(buildTimeline(build, !builds.length));
  if (recent.length) {
    const history = detail("recent", `Recent operations (${recent.length})`, "rm-recent");
    fillOnOpen(history, () => processList(state, processes, recent, { recent: true, featured, expanded }), expanded);
    monitor.append(history);
  }
  return monitor;
}
