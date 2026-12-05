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
const runKey = `aiquant-analysis-run:${scope}:${market}:${symbol}`;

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
    if (active && settings && runId && get("report").hidden) showRun(runId);
  });
}

async function request(path, options = {}, file = false) {
  const response = await fetch(api + path, {
    ...options, cache: "no-store", headers: {
      "X-Research-Workspace": owner, ...(options.body && {"Content-Type": "application/json"}),
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(typeof payload.detail === "string" ? payload.detail : tr("请求失败，请检查设置。", "Request failed. Check the settings."));
  }
  return file ? response.text() : response.json();
}

function choices(select, values) {
  select.replaceChildren(...values.map(([value, label]) => new Option(label, value)));
}

function enableTasks() {
  const ready = settings?.root && catalog?.status === "ready" && !submitting &&
    (get("backend").value !== "workbuddy" || get("model").value);
  get("tasks").querySelectorAll("button").forEach((button) => { button.disabled = !ready; });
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

async function loadCatalog(refresh = false) {
  const backend = get("backend").value;
  const previous = refresh ? get("model").value : "";
  const revision = ++catalogVersion;
  catalog = null;
  enableTasks();
  get("model").disabled = true;
  get("effort").disabled = true;
  get("catalog").textContent = tr("正在读取 CLI 和模型列表…", "Checking CLI and models…");
  try {
    const result = await request("/catalog/" + backend + (refresh ? "?refresh=true" : ""));
    if (revision !== catalogVersion) return;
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
      launch_failed: tr("CLI 已找到，但无法启动或读取版本。", "CLI was found but could not start or report its version."),
      failed: tr("模型目录查询失败，可刷新或使用 CLI 默认模型。", "Model discovery failed. Refresh or use the CLI default model."),
      ready: tr("模型列表已加载。", "Model catalog loaded."),
    };
    get("catalog").textContent = messages[catalog.status === "ready" ? catalog.catalog_status : catalog.status] ||
      tr("模型目录暂无结果，可尝试 CLI 默认模型。", "The catalog returned no results. Try the CLI default model.");
    applyModel();
  } catch (error) {
    if (revision === catalogVersion) get("catalog").textContent = error.message;
  }
}

function clearReport() {
  get("download").hidden = true;
  get("report").hidden = true;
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
      li.textContent = event.text;
      return li;
    }));
    events.scrollTop = events.scrollHeight;
    get("cancel").hidden = row.status !== "running";
    if (row.status === "running") {
      pollTimer = setTimeout(() => showRun(identifier), settings.poll_ms);
    } else if (["completed", "partial"].includes(row.status)) {
      const html = await request(path + "/html", {}, true);
      if (revision !== viewRevision || !active) return;
      get("report").srcdoc = html;
      get("report").hidden = false;
      reportUrl = URL.createObjectURL(new Blob([html], {type: "text/html;charset=utf-8"}));
      get("download").href = reportUrl;
      get("download").hidden = false;
    }
    if (row.status !== "running") await loadHistory();
  } catch (error) {
    if (identifier === runId) get("status").textContent = error.message;
  }
}

async function loadHistory() {
  const rows = await request("/runs?" + new URLSearchParams({scope, market, symbol}));
  get("history").replaceChildren(...rows.map((row) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = row.title || settings.tasks[row.request.page_task]?.label[lang] || row.status;
    button.addEventListener("click", () => showRun(row.run_id));
    return button;
  }));
}

get("backend").addEventListener("change", () => loadCatalog());
get("refresh").addEventListener("click", () => loadCatalog(true));
get("model").addEventListener("change", applyModel);
get("cancel").addEventListener("click", async () => {
  const identifier = runId;
  try {
    await request("/runs/" + identifier + "/cancel", {method: "POST"});
    if (identifier === runId) {
      get("status").textContent = tr("正在停止分析…", "Stopping analysis…");
      await showRun(identifier);
    }
  } catch (error) {
    get("status").textContent = error.message;
  }
});
get("controls").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!event.submitter?.dataset.task || submitting) return;
  const data = Object.fromEntries(new FormData(event.currentTarget));
  const model = data.model === "__manual__" ? get("manual").value.trim() : data.model || "";
  submitting = true;
  enableTasks();
  get("status").textContent = tr("正在创建分析任务…", "Starting analysis…");
  try {
    const row = await request("/runs", {method: "POST", body: JSON.stringify({
      ...data, scope, market, symbol, model, task: event.submitter.dataset.task, language: lang,
    })});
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
  await Promise.all([loadCatalog(), loadHistory()]);
  const previous = sessionStorage.getItem(runKey);
  if (embedded && /^[a-f0-9]{32}$/.test(previous || "")) await showRun(previous);
}).catch((error) => { get("status").textContent = error.message; });
