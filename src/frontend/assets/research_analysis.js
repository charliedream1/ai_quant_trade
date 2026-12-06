"use strict";

const query = new URLSearchParams(location.search);
const lang = query.get("lang") === "en" ? "en" : "zh";
const scope = query.get("scope") === "stock" ? "stock" : "market";
const market = ["CN", "HK", "US"].includes(query.get("market")) ? query.get("market") : "CN";
const symbol = scope === "stock" ? query.get("symbol") || "" : "";
const api = document.body.dataset.api;
const embedded = query.get("embedded") === "1" && parent !== window;
const get = (id) => document.getElementById(id);
const tr = (zh, en) => lang === "zh" ? zh : en;
const ownerKey = "aiquant-research-workspace";
const savedOwner = localStorage.getItem(ownerKey);
const owner = /^[a-f0-9]{32}$/.test(savedOwner || "") ? savedOwner :
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
localStorage.setItem(ownerKey, owner);
let catalogVersion = 0, catalog, settings, runId, pollTimer, reportUrl, submitting = false, active = true, viewRevision = 0;
let runningReport = false, refreshing = false, cancelling = false;
const runKey = `aiquant-analysis-run:${scope}:${market}:${symbol}`;
const requestTimeout = Number(document.body.dataset.requestTimeout);

const darkPreference = matchMedia("(prefers-color-scheme: dark)");
const themeKey = "all-in-one-ui-theme";
function applyTheme(preference = localStorage.getItem(themeKey) || document.documentElement.dataset.themePreference) {
  document.documentElement.dataset.theme =
    preference === "dark" || (preference === "system" && darkPreference.matches) ? "dark" : "light";
}
applyTheme();
darkPreference.addEventListener("change", () => applyTheme());
addEventListener("storage", (event) => { if (event.key === themeKey) applyTheme(); });
addEventListener("message", (event) => {
  if (event.origin === location.origin && event.data?.type === "aiquant:theme") applyTheme(event.data.theme);
});

document.documentElement.lang = lang;
document.querySelectorAll("[data-en]").forEach((el) => { if (lang === "en") el.textContent = el.dataset.en; });
get("heading").textContent = scope === "stock" ? tr("个股 AI 分析", "Stock AI Analysis") : tr("市场 AI 分析", "Market AI Analysis");
document.title = get("heading").textContent;
get("context").textContent = [market, symbol].filter(Boolean).join(" · ");
const returnUrl = new URL(document.body.dataset.app, location.origin);
returnUrl.search = new URLSearchParams({module: "market", view: scope === "stock" ? "stock" : "analysis", market});
if (query.get("tab")) returnUrl.searchParams.set("tab", query.get("tab"));
if (symbol) returnUrl.searchParams.set("symbol", symbol);
get("return").href = returnUrl;
if (embedded) {
  document.body.classList.add("embedded-analysis");
  get("return").addEventListener("click", (event) => {
    event.preventDefault();
    parent.postMessage({type: "aiquant:close-market-analysis"}, location.origin);
  });
  addEventListener("message", ({source, origin, data}) => {
    if (source !== parent || origin !== location.origin || data?.type !== "aiquant:analysis-visibility") return;
    if (active === Boolean(data.active)) return;
    active = Boolean(data.active);
    viewRevision++;
    clearTimeout(pollTimer);
    if (active && settings && runId && get("report-viewer").hidden) showRun(runId);
  });
}

async function request(path, options = {}, file = false) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), requestTimeout);
  try {
    const response = await fetch(api + path, {
      ...options, signal: controller.signal, cache: "no-store", headers: {
        "X-Research-Workspace": owner, ...(options.body && {"Content-Type": "application/json"}),
      },
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      const error = new Error(typeof payload.detail === "string" ? payload.detail : tr("请求失败，请检查设置。", "Request failed. Check the settings."));
      error.status = response.status;
      throw error;
    }
    return await (file ? response.text() : response.json());
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error(tr("请求超时，请重试。", "The request timed out. Try again."));
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

function choices(select, values) {
  select.replaceChildren(...values.map(([value, label]) => new Option(label, value)));
}

function taskBlocker() {
  if (!settings) return tr("正在读取报告配置。", "Loading report settings.");
  if (!settings.root) return tr("没有可用的报告输出目录。请检查上方存储设置。", "Check the output directory settings above.");
  if (submitting || runningReport) return tr("报告任务正在运行。", "A report is in progress.");
  if (!catalog && refreshing) return tr("正在检查 CLI。", "Checking CLI availability.");
  if (catalog?.status === "auth_required") return tr("WorkBuddy 登录验证未通过，可切换到 Codex。", "WorkBuddy login could not be verified. You can switch to Codex.");
  if (catalog?.status !== "ready") return tr("当前 CLI 无法运行。请切换 CLI 或刷新检查。", "Switch to an available CLI or refresh the check.");
  if (get("backend").value === "workbuddy" && !get("model").value) {
    return tr("请选择可用的 WorkBuddy 模型。", "Select an available WorkBuddy model.");
  }
  if (get("model").value === "__manual__" && !get("manual").value.trim()) {
    return tr("请输入模型 ID。", "Enter a model ID.");
  }
  return "";
}

function enableTasks() {
  const blocked = taskBlocker();
  get("task-readiness").textContent = blocked;
  get("task-readiness").hidden = !blocked;
  get("tasks").querySelectorAll("button").forEach((button) => { button.disabled = Boolean(blocked); });
  get("refresh").disabled = refreshing;
  get("cancel").disabled = cancelling;
}

function applyModel() {
  const row = catalog?.rows.find((item) => item.id === get("model").value);
  const efforts = (catalog?.efforts || []).filter((item) => !item || !row?.efforts || row.efforts.includes(item));
  const names = {low: tr("低", "Low"), medium: tr("中", "Medium"), high: tr("高", "High"), xhigh: tr("极高", "Extra high")};
  choices(get("effort"), efforts.map((item) => [item, names[item] || item || tr("CLI 默认", "CLI default")]));
  get("effort").disabled = efforts.length < 2;
  const capability = [];
  if (efforts.length < 2) capability.push(tr("思考强度由当前 CLI 或模型决定。", "The current CLI or model controls reasoning effort."));
  if (catalog?.permissions.length === 1) capability.push(tr("当前报告使用只读模式。", "This report uses read-only mode."));
  get("capability").textContent = capability.join(" ");
  get("manual-field").hidden = get("model").value !== "__manual__";
  enableTasks();
}

function displayUsage(usage = {}) {
  const text = [];
  if (Object.hasOwn(usage.tokens || {}, "input_tokens")) {
    text.push(tr("输入 Token", "Input tokens") + " " + usage.tokens.input_tokens.toLocaleString());
  }
  if (Object.hasOwn(usage.tokens || {}, "output_tokens")) {
    text.push(tr("输出 Token", "Output tokens") + " " + usage.tokens.output_tokens.toLocaleString());
  }
  if (typeof usage.reported_usd === "number") {
    text.push(tr("CLI 报告成本", "CLI-reported cost") + " " + usage.reported_usd + " USD");
  }
  get("reported-usage").textContent = text.join(" · ");
  get("reported-usage").hidden = !text.length;
}

async function loadCatalog(refresh = false, fallback = false) {
  if (refresh && refreshing) return;
  const backend = get("backend").value;
  const previous = refresh ? get("model").value : null;
  const revision = ++catalogVersion;
  refreshing = true;
  catalog = null;
  enableTasks();
  get("model").disabled = true;
  get("effort").disabled = true;
  get("catalog").textContent = tr("正在读取 CLI 和模型列表…", "Checking CLI and models…");
  try {
    const result = await request("/catalog/" + backend + (refresh ? "?refresh=true" : ""));
    if (revision !== catalogVersion) return;
    if (fallback && backend === "workbuddy" && (result.status !== "ready" || !result.default_model)) {
      get("backend").value = "codex";
      return await loadCatalog();
    }
    catalog = result;
    const models = backend === "codex" ? [["", tr("CLI 默认模型", "CLI default model")]] : [];
    catalog.rows.forEach((row) => models.push([row.id, [row.name, row.billing].filter(Boolean).join(" · ")]));
    if (catalog.manual) models.push(["__manual__", tr("手动填写…", "Enter model ID…")]);
    choices(get("model"), models);
    const selected = models.some(([id]) => id === previous) ? previous : catalog.default_model;
    get("model").value = selected === null ? "" : selected || "";
    get("model").disabled = !models.length;
    const labels = {"read-only": tr("只读", "Read only"), "workspace-write": tr("仅写入本次报告工作区", "Write to this report workspace")};
    choices(get("permission"), catalog.permissions.map((item) => [item, labels[item]]));
    get("permission").disabled = catalog.permissions.length < 2;
    const messages = {
      missing: tr("服务器未检测到该 CLI。检查安装或可执行文件配置。", "CLI was not found on the server. Check the installation or executable setting."),
      auth_required: tr("WorkBuddy 登录验证未通过。", "WorkBuddy login could not be verified."),
      launch_failed: tr("CLI 已找到，但无法启动或读取版本。", "CLI was found but could not start or report its version."),
      failed: tr("模型目录查询失败，可刷新或使用 CLI 默认模型。", "Model discovery failed. Refresh or use the CLI default model."),
      ready: tr("模型列表已加载。", "Model catalog loaded."),
    };
    get("catalog").textContent = messages[catalog.status === "ready" ? catalog.catalog_status : catalog.status] ||
      tr("模型目录暂无结果，可尝试 CLI 默认模型。", "The catalog returned no results. Try the CLI default model.");
    applyModel();
  } catch (error) {
    if (revision !== catalogVersion) return;
    if (fallback && backend === "workbuddy") {
      get("backend").value = "codex";
      return await loadCatalog();
    }
    get("catalog").textContent = error.message;
  } finally {
    if (revision === catalogVersion) {
      refreshing = false;
      enableTasks();
    }
  }
}

function clearReport() {
  get("download").hidden = true;
  get("report-viewer").hidden = true;
  get("report").removeAttribute("srcdoc");
  if (reportUrl) URL.revokeObjectURL(reportUrl);
  reportUrl = null;
}

async function showRun(identifier) {
  clearTimeout(pollTimer);
  runId = identifier;
  sessionStorage.setItem(runKey, identifier);
  if (!active) return;
  const revision = ++viewRevision;
  clearReport();
  const path = "/runs/" + identifier;
  try {
    const row = await request(path);
    if (revision !== viewRevision || !active) return;
    const captions = {
      running: tr("分析正在运行", "Analysis running"), cancelled: tr("已取消", "Cancelled"),
      interrupted: tr("上次分析已中断，可以重新生成", "Previous analysis was interrupted. You can generate a new report."),
      failed: tr("分析失败", "Analysis failed"), partial: tr("报告已生成，请核对证据覆盖", "Report saved. Review evidence coverage."),
      completed: tr("分析完成", "Analysis complete"),
    };
    if (row.status === "running" && row.events.some((event) => event.kind === "cancellation")) {
      captions.running = tr("正在停止分析…", "Stopping analysis…");
    }
    const parameters = row.request;
    displayUsage(row.reported_usage);
    get("status").textContent = [captions[row.status] || row.status, parameters.backend, parameters.model_name,
      parameters.reasoning_effort, parameters.access_mode, parameters.start_date + " – " + parameters.end_date].filter(Boolean).join(" · ");
    const events = get("events");
    events.replaceChildren(...row.events.map((event) => {
      const li = document.createElement("li");
      li.textContent = event.kind === "cli" && event.time ? `${event.time} · ${event.text}` : event.text;
      return li;
    }));
    events.scrollTop = events.scrollHeight;
    runningReport = row.status === "running";
    get("cancel").hidden = !runningReport;
    get("history").querySelectorAll("button").forEach((button) => { button.disabled = runningReport; });
    enableTasks();
    if (row.status === "running") {
      pollTimer = setTimeout(() => showRun(identifier), settings.poll_ms);
    } else if (["completed", "partial"].includes(row.status)) {
      const html = await request(path + "/html", {}, true);
      if (revision !== viewRevision || !active) return;
      get("report").srcdoc = html;
      get("report-viewer").hidden = false;
      reportUrl = URL.createObjectURL(new Blob([html], {type: "text/html;charset=utf-8"}));
      get("download").href = reportUrl;
      get("download").hidden = false;
    }
    if (row.status !== "running") void loadHistory();
  } catch (error) {
    if (identifier === runId && revision === viewRevision && active) {
      get("status").textContent = error.message;
      if (error.status === 404) {
        sessionStorage.removeItem(runKey);
        runId = null;
        runningReport = false;
        get("cancel").hidden = true;
        get("history").querySelectorAll("button").forEach((button) => { button.disabled = false; });
        enableTasks();
      }
      if (runningReport) pollTimer = setTimeout(() => showRun(identifier), settings.poll_ms);
    }
  }
}

async function loadHistory() {
  try {
    const rows = await request("/runs?" + new URLSearchParams({scope, market, symbol}));
    get("history").replaceChildren(...rows.map((row) => {
      const button = document.createElement("button");
      button.type = "button";
      button.disabled = runningReport;
      button.textContent = row.title || settings.tasks[row.request.page_task]?.label[lang] || row.status;
      button.addEventListener("click", () => showRun(row.run_id));
      return button;
    }));
  } catch {
    get("history").textContent = tr("暂时无法读取报告历史。", "Report history is temporarily unavailable.");
  }
}

get("backend").addEventListener("change", () => loadCatalog());
get("refresh").addEventListener("click", () => loadCatalog(true));
get("model").addEventListener("change", applyModel);
const viewer = get("report-viewer");
const zoomRange = {minimum: 60, maximum: 160, step: 10, normal: 100};
let zoom = zoomRange.normal;
function setZoom(value) {
  zoom = Math.min(zoomRange.maximum, Math.max(zoomRange.minimum, value));
  viewer.style.setProperty("--report-scale", String(zoom / zoomRange.normal));
  get("zoom-reset").textContent = zoom + "%";
  get("zoom-in").disabled = zoom === zoomRange.maximum;
  get("zoom-out").disabled = zoom === zoomRange.minimum;
}
get("zoom-in").addEventListener("click", () => setZoom(zoom + zoomRange.step));
get("zoom-out").addEventListener("click", () => setZoom(zoom - zoomRange.step));
get("zoom-reset").addEventListener("click", () => setZoom(zoomRange.normal));
function fullscreenLabel() {
  const expanded = document.fullscreenElement === viewer || viewer.classList.contains("viewer-expanded");
  get("report-fullscreen").textContent = expanded ? tr("退出全屏", "Exit full screen") : tr("全屏", "Full screen");
  get("report-fullscreen").setAttribute("aria-pressed", String(expanded));
}
get("report-fullscreen").addEventListener("click", async () => {
  if (document.fullscreenElement === viewer) {
    await document.exitFullscreen();
  } else if (viewer.classList.contains("viewer-expanded")) {
    viewer.classList.remove("viewer-expanded");
  } else {
    try { await viewer.requestFullscreen(); }
    catch { viewer.classList.add("viewer-expanded"); }
  }
  fullscreenLabel();
});
document.addEventListener("fullscreenchange", fullscreenLabel);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    viewer.classList.remove("viewer-expanded");
    fullscreenLabel();
  }
});
get("manual").addEventListener("input", enableTasks);
get("cancel").addEventListener("click", async () => {
  if (cancelling || !runningReport) return;
  const identifier = runId;
  cancelling = true;
  enableTasks();
  try {
    await request("/runs/" + identifier + "/cancel", {method: "POST"});
    if (identifier === runId) {
      get("status").textContent = tr("正在停止分析…", "Stopping analysis…");
      await showRun(identifier);
    }
  } catch (error) {
    get("status").textContent = error.message;
  } finally {
    cancelling = false;
    enableTasks();
  }
});
get("controls").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!event.submitter?.dataset.task || taskBlocker()) return;
  const data = Object.fromEntries(new FormData(event.currentTarget));
  const model = get("model").value === "__manual__" ? get("manual").value.trim() : get("model").value;
  submitting = true;
  enableTasks();
  get("status").textContent = tr("正在创建分析任务…", "Starting analysis…");
  try {
    const row = await request("/runs", {method: "POST", body: JSON.stringify({
      ...data, scope, market, symbol, model, effort: get("effort").value, permission: get("permission").value,
      task: event.submitter.dataset.task, language: lang,
    })});
    runningReport = true;
    await showRun(row.run_id);
  } catch (error) {
    get("status").textContent = error.message;
  } finally {
    submitting = false;
    enableTasks();
  }
});

request("/settings?" + new URLSearchParams({scope, market})).then(async (result) => {
  settings = result;
  get("backend").value = result.default_backend;
  get("backend").disabled = false;
  get("start").value = result.start_date;
  get("end").value = get("end").max = result.end_date;
  get("root").textContent = result.root || result.storage_error;
  const accounts = get("account-usage");
  const label = document.createElement("small");
  label.textContent = tr("账户余额请查看官方用量", "See official usage for account balances");
  accounts.append(label);
  for (const [name, href] of Object.entries(result.account_usage_links || {})) {
    const link = document.createElement("a");
    link.href = href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = name === "workbuddy" ? "WorkBuddy" : "TRAE";
    accounts.append(link);
  }
  const preferred = query.get("tab");
  Object.entries(result.tasks).forEach(([task, preset]) => {
    const button = document.createElement("button");
    button.type = "submit";
    button.textContent = preset.label[lang];
    button.dataset.task = task;
    button.disabled = true;
    if (preferred && preferred === preset.preferred_tab) button.dataset.preferred = "";
    get("tasks").append(button);
  });
  const previous = sessionStorage.getItem(runKey);
  runningReport = embedded && /^[a-f0-9]{32}$/.test(previous || "");
  void loadHistory();
  if (runningReport) void showRun(previous);
  await loadCatalog(false, true);
}).catch((error) => { get("status").textContent = error.message; });
