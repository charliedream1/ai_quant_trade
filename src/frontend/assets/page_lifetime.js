// Runs before Gradio hydrates so captured fetch references carry page ownership.
(() => {
  const preview = /\/file-previews\/[a-f0-9]{32}\/view$/.test(location.pathname);
  if (window.aiquantPageWork || (!preview && !/\/app\/[^/]+\/?$/.test(location.pathname))) return;
  const nativeFetch = window.fetch.bind(window);
  const NativeEventSource = window.EventSource;
  const query = new URLSearchParams(location.search);
  const prefix = document.currentScript.src.replace(/\/workspace\/lifetime\.js.*$/, "");
  const embedded = query.get("embedded") === "1" || (preview && parent !== window);
  const randomOwner = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), byte =>
    byte.toString(16).padStart(2, "0")).join("");
  const parentScope = () => {
    try { return embedded && parent.aiquantWorkspaceLifetime; } catch { return null; }
  };
  let state = preview ? {owner: randomOwner(), revision: 1, view: "preview"} : query.get("page_owner")
    ? {owner: query.get("page_owner"), revision: Number(query.get("page_revision")) || 1, view: query.get("view"), market: query.get("market")}
    : parentScope() || {owner: randomOwner(), revision: 1};
  let active = true;
  let activation;
  const controllers = new Map(), streams = new Set(), queued = new Map();
  const pendingActions = new Map();
  const cancelledViews = new Set();
  const directPrediction = (url) => /\/gradio_api\/(?:run|api)\//.test(url.pathname);
  const dependencyFor = (request) => {
    const config = document.querySelector("gradio-app")?.config || window.gradio_config;
    const dependency = config?.dependencies?.find((row) => row.id === request?.fn_index);
    return {config, dependency};
  };
  const actionFor = (request) => {
    const {config, dependency} = dependencyFor(request);
    const component = dependency?.targets?.map(([id, event]) =>
      event === "click" && config.components.find((item) => item.id === id && item.type === "button")
    ).find(Boolean);
    if (!component) return null;
    const selector = component.props?.elem_id || "component-" + component.id;
    const buttons = ["market-news-query", "market-news-sync"].includes(selector)
      ? ["market-news-query", "market-news-sync"] : [selector];
    const key = JSON.stringify([state.revision, request.session_hash, buttons]);
    if (pendingActions.has(key)) return pendingActions.get(key);
    return {
      key,
      buttons: buttons.map((id) => {
        const element = document.getElementById(id);
        return element?.matches("button") ? element : element?.querySelector("button");
      }).filter(Boolean),
    };
  };
  const release = (action) => {
    if (!action || pendingActions.get(action.key) !== action) return;
    pendingActions.delete(action.key);
    action.buttons.forEach((button) => {
      button.removeAttribute("aria-busy");
      button.removeAttribute("aria-disabled");
    });
  };
  const endEvent = (prefix, session) => {
    if (/"msg"\s*:\s*"close_stream"/.test(prefix)) {
      queued.forEach((item, id) => {
        if (item.body.session_hash !== session) return;
        release(item.action);
        queued.delete(id);
      });
      return;
    }
    if (!/"msg"\s*:\s*"process_completed"/.test(prefix)) return;
    const event = prefix.match(/"event_id"\s*:\s*"([^"]+)"/)?.[1];
    if (!event) return;
    release(queued.get(event)?.action);
    queued.delete(event);
  };
  const observeQueue = async (response, session) => {
    const reader = response.body?.getReader();
    if (!reader) return;
    const decoder = new TextDecoder();
    let prefix = "", newline = false;
    try {
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        const parts = decoder.decode(value, {stream: true}).replace(/\r/g, "").split("\n");
        for (let index = 0; index < parts.length; index++) {
          const part = parts[index];
          if (newline && !part && index < parts.length - 1) {
            endEvent(prefix, session);
            prefix = "";
          } else if (prefix.length < __EVENT_PREFIX_CHARS__) {
            prefix += part.slice(0, __EVENT_PREFIX_CHARS__ - prefix.length);
          }
          if (index < parts.length - 1) newline = true;
          else if (part) newline = false;
        }
      }
    } catch { /* The SDK handles disconnects and reconnection. */ }
    finally { reader.releaseLock(); }
  };
  document.addEventListener("click", (event) => {
    const button = event.target.closest?.("button");
    if (button?.dataset.graphCancel) {
      const control = document.getElementById(button.dataset.graphCancel);
      (control?.matches("button") ? control : control?.querySelector("button"))?.click();
      return;
    }
    const graphStatus = {"rule-graph-start": "rule-graph-status", "model-graph-generate": "model-graph-status"};
    if (button?.getAttribute("aria-busy") !== "true" &&
        !document.getElementById(graphStatus[button?.id])?.querySelector(".graph-task-progress:not([hidden])")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
  }, true);
  const banner = () => {
    if (!document.body) return;
    let element = document.getElementById("page-work-cancelled");
    if (!element) {
      element = document.createElement("p"); element.id = "page-work-cancelled";
      element.setAttribute("role", "status"); element.className = "no-i18n";
      element.textContent = __CANCELLED_MESSAGE__;
      element.style.cssText = "padding:10px 16px;margin:8px;border:1px solid #d5a500;border-radius:6px;font:14px sans-serif";
      document.body.prepend(element);
    }
    element.hidden = !active || !cancelledViews.has(state.view);
  };
  const signal = (action, value = state) => nativeFetch(prefix + "/workspace/lifetime", {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({owner: value.owner, revision: value.revision, action,
      module: location.pathname.match(/\/app\/([^/]+)/)?.[1] || "preview", view: value.view || "unknown"}), keepalive: true,
  }).catch(() => {});
  const abort = () => {
    queued.forEach((item) => nativeFetch(item.url, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(item.body),
    }).catch(() => {}));
    queued.clear();
    pendingActions.forEach(release);
    controllers.forEach((url, controller) => {
      // Let Gradio deliver its normal close_stream after /cancel. Abrupt SSE disconnects
      // trigger an upstream async-generator error on some supported Gradio releases.
      if (!url.pathname.endsWith("/queue/data") && !directPrediction(url)) {
        controller.abort();
        controllers.delete(controller);
      }
    });
    streams.forEach((stream) => { if (!stream.url.includes("/queue/data")) stream.close(); });
  };
  const deactivate = () => {
    if (!active) return;
    if (controllers.size || queued.size) cancelledViews.add(state.view);
    active = false;
    abort();
    signal("deactivate");
    banner();
    window.dispatchEvent(new Event("aiquant:page-suspended"));
    document.querySelectorAll(".graph-task-progress").forEach((card) => { card.hidden = true; });
    document.querySelectorAll(".section-loading").forEach((section) => {
      section.classList.remove("section-loading"); section.classList.add("section-cancelled");
    });
  };
  const activate = (next) => {
    if (next && next.owner === state.owner && next.revision < state.revision) return;
    if (next && (next.owner !== state.owner || next.revision !== state.revision)) {
      abort();
      document.querySelectorAll(".graph-task-progress").forEach((card) => { card.hidden = true; });
      state = {...next};
    } else if (!active && !next) state = {...state, revision: state.revision + 1};
    active = true;
    activation = signal("activate");
    banner();
    window.dispatchEvent(new Event("aiquant:page-resumed"));
  };
  window.aiquantPageWork = {activate, deactivate, get state() { return {...state}; }, get active() { return active; }};
  const isWork = (url) => url.origin === location.origin &&
    ((/\/gradio_api\//.test(url.pathname) && !/\/heartbeat\//.test(url.pathname)) ||
      /\/api\/.*\/(?:stream|events|preview)/.test(url.pathname) || /\/file-previews\//.test(url.pathname));
  const skippedPrediction = (options) => {
    const request = typeof options.body === "string" ? JSON.parse(options.body) : {};
    const {dependency} = dependencyFor(request);
    const outputs = (dependency?.outputs || []).map(() => ({__type__: "update"}));
    return new Response(JSON.stringify({data: outputs, is_generating: false}), {
      headers: {"Content-Type": "application/json"},
    });
  };
  window.fetch = async (input, options = {}) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (!isWork(url)) return nativeFetch(input, options);
    // One Gradio queue feed carries responses for both old and new views in this frame.
    // Navigation cancels individual events, so the feed itself must survive revision changes.
    const queueFeed = url.pathname.endsWith("/queue/data");
    const queueJoin = url.pathname.endsWith("/queue/join");
    const prediction = directPrediction(url);
    if (!active && prediction) return skippedPrediction(options);
    if (!active && !queueFeed) throw new DOMException("Page navigation cancelled the request", "AbortError");
    const ticket = state.revision, controller = new AbortController();
    if (!queueFeed && activation) await activation;
    if (!queueFeed && (!active || ticket !== state.revision)) {
      if (prediction) return skippedPrediction(options);
      throw new DOMException("Stale page request", "AbortError");
    }
    let body;
    if ((prediction || queueJoin) && typeof options.body === "string") {
      try { body = JSON.parse(options.body); } catch { /* Let Gradio validate its payload. */ }
    }
    const action = actionFor(body);
    if (action?.request) {
      return queueJoin ? (await action.request).clone() : skippedPrediction(options);
    }
    if (action) {
      pendingActions.set(action.key, action);
      action.buttons.forEach((button) => {
        button.setAttribute("aria-busy", "true");
        button.setAttribute("aria-disabled", "true");
      });
    }
    cancelledViews.delete(state.view); banner();
    controllers.set(controller, url);
    const original = options.signal || (input instanceof Request ? input.signal : null);
    const stop = () => controller.abort();
    if (original?.aborted) stop(); else original?.addEventListener("abort", stop, {once: true});
    const headers = new Headers(options.headers || (input instanceof Request ? input.headers : undefined));
    if (!queueFeed) {
      headers.set("x-aiquant-page", state.owner);
      headers.set("x-aiquant-revision", String(ticket));
    }
    try {
      const request = nativeFetch(input, {...options, headers, signal: controller.signal});
      if (action) action.request = request;
      const response = await request;
      if (prediction && (response.status === 204 || !active || ticket !== state.revision)) {
        controllers.delete(controller);
        release(action);
        return skippedPrediction(options);
      }
      if (queueJoin) {
        const result = await response.clone().json().catch(() => ({}));
        if (body && result.event_id) queued.set(result.event_id, {
          url: url.href.replace("/queue/join", "/cancel"),
          body: {session_hash: body.session_hash, fn_index: body.fn_index, event_id: result.event_id},
          action,
        });
        else release(action);
      }
      if (queueFeed) void observeQueue(response.clone(), url.searchParams.get("session_hash"));
      if (!queueFeed && (!active || ticket !== state.revision)) throw new DOMException("Stale page result", "AbortError");
      // Keep streaming bodies abortable until consumed; completed responses retain no controllers.
      for (const method of ["json", "text", "arrayBuffer", "blob", "formData"]) {
        const consume = response[method].bind(response);
        response[method] = async (...values) => {
          try { return await consume(...values); }
          finally { controllers.delete(controller); if (prediction) release(action); }
        };
      }
      if (response.body) {
        const getReader = response.body.getReader.bind(response.body);
        response.body.getReader = (...values) => {
          const reader = getReader(...values), read = reader.read.bind(reader);
          reader.read = async (...items) => {
            try {
              const value = await read(...items);
              if (value.done) controllers.delete(controller);
              return value;
            } catch (error) { controllers.delete(controller); throw error; }
          };
          return reader;
        };
      } else controllers.delete(controller);
      return response;
    } catch (error) { controllers.delete(controller); release(action); throw error; }
    finally { original?.removeEventListener("abort", stop); }
  };
  window.EventSource = class extends NativeEventSource {
    constructor(input, options) {
      const url = new URL(input, location.href);
      const scoped = isWork(url) && !url.pathname.endsWith("/queue/data");
      if (scoped) {
        url.searchParams.set("page_owner", state.owner);
        url.searchParams.set("page_revision", state.revision);
      }
      super(url, options);
      if (url.origin === location.origin && url.pathname.endsWith("/queue/data")) {
        this.addEventListener("message", (event) =>
          endEvent(event.data.slice(0, __EVENT_PREFIX_CHARS__), url.searchParams.get("session_hash")));
      }
      if (scoped) {
        streams.add(this);
        if (!active) this.close();
      }
    }
    close() { streams.delete(this); super.close(); }
  };
  // Gradio timers can continue while cached iframes are hidden. Skip their work there.
  const nativeInterval = window.setInterval.bind(window);
  window.setInterval = (fn, delay, ...args) => nativeInterval((...values) => {
    if (active && typeof fn === "function") fn(...values);
  }, delay, ...args);
  nativeInterval(() => { if (active) signal("activate"); }, __HEARTBEAT_MS__);
  window.addEventListener("pagehide", deactivate);
  window.addEventListener("pageshow", (event) => { if (event.persisted && !embedded) activate(); });
  document.addEventListener("DOMContentLoaded", banner, {once: true});
  window.addEventListener("message", (event) => {
    if (event.origin !== location.origin || event.source !== parent || !embedded) return;
    if (preview) {
      if (event.data?.type === "aiquant:preview-suspend") deactivate();
      if (event.data?.type === "aiquant:preview-resume" && !active) activate();
      return;
    }
    if (event.data?.type === "aiquant:deactivate" && (!event.data.revision || event.data.revision === state.revision)) deactivate();
    if (event.data?.type === "aiquant:select-view" && event.data.page_scope) activate(event.data.page_scope);
  });
  // A frame can finish loading after its parent has already selected another module.
  if (embedded && (preview ? !parent.aiquantPageWork?.active :
      parentScope()?.module !== location.pathname.match(/\/app\/([^/]+)/)?.[1] ||
      parentScope()?.revision !== state.revision)) deactivate();
  else activate();
})();
