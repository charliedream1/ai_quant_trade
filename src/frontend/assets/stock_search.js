const bindStockSearch = ({market, active, commit, currentSymbol, delay, limit}) => {
  const field = () => document.querySelector("#fundamentals-symbol textarea, #fundamentals-symbol input");
  const list = () => document.getElementById("stock-suggestions");
  const status = () => document.getElementById("stock-search-status");
  let timer, controller, rows = [], selected = -1, focusValue;
  const announce = (text) => {
    if (status()) status().textContent = window.aiquantTranslate?.(text) || text;
  };

  const close = () => {
    clearTimeout(timer);
    controller?.abort();
    controller = undefined;
    rows = [];
    selected = -1;
    const results = list();
    if (results) {
      results.replaceChildren();
      results.hidden = true;
    }
    field()?.setAttribute("aria-expanded", "false");
    field()?.removeAttribute("aria-activedescendant");
    announce("");
  };
  const choose = (row) => {
    close();
    commit(row.symbol);
  };
  const exact = (value) => rows.find((row) =>
    [row.symbol, row.name, row.abbr].some((text) => String(text || "").toLowerCase() === value.toLowerCase()));
  const validCode = (value) => {
    const patterns = {CN: /^(?:(?:SH|SZ|BJ)\d{6}|\d{6}(?:\.(?:SH|SZ|BJ))?)$/i,
      HK: /^(?:HK\d{4,5}|\d{4,5}(?:\.HK)?)$/i, US: /^[A-Z][A-Z0-9.-]{0,9}$/i};
    return patterns[market()]?.test(value);
  };
  const show = (results) => {
    const options = rows.map((row, index) => {
      const option = document.createElement("button");
      option.type = "button";
      option.id = `stock-option-${index}`;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.tabIndex = -1;
      option.textContent = `${row.name} · ${row.symbol} · ${row.exchange || row.market}`;
      option.addEventListener("mousedown", (event) => event.preventDefault());
      option.addEventListener("click", () => choose(row));
      return option;
    });
    results.replaceChildren(...options);
    results.hidden = !options.length;
    announce(options.length ? "" : "未找到匹配的证券");
    field()?.setAttribute("aria-expanded", String(Boolean(options.length)));
  };
  const schedule = () => {
    close();
    const input = field(), results = list(), query = input?.value.trim();
    if (!query || query.length > 64 || !results || !active()) return;
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-controls", results.id);
    const scope = market();
    announce("正在查找证券…");
    timer = setTimeout(async () => {
      const request = new AbortController();
      controller = request;
      const url = new URL(results.dataset.url, location.href);
      url.search = new URLSearchParams({query, market: scope, limit});
      try {
        const response = await fetch(url, {signal: request.signal});
        if (!response.ok) throw new Error("Stock lookup failed");
        const payload = await response.json();
        if (controller !== request || !active() || scope !== market() || input.value.trim() !== query) return;
        rows = Array.isArray(payload.data) ? payload.data : [];
        show(results);
      } catch (error) {
        if (controller === request) {
          close();
          announce("证券搜索暂不可用，请重试。");
        }
      }
    }, delay);
  };
  document.addEventListener("input", (event) => {
    if (event.isTrusted && !event.isComposing && event.target === field()) schedule();
  });
  document.addEventListener("compositionend", (event) => { if (event.target === field()) schedule(); });
  document.addEventListener("focusin", (event) => {
    if (event.target !== field() || !active()) return;
    focusValue = event.target.value.trim();
    schedule();
  });
  document.addEventListener("keydown", (event) => {
    if (event.target !== field() || event.isComposing || !active()) return;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    } else if (["ArrowDown", "ArrowUp"].includes(event.key) && rows.length) {
      event.preventDefault();
      selected = selected < 0 ? (event.key === "ArrowDown" ? 0 : rows.length - 1)
        : (selected + (event.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
      for (const [index, option] of [...list().children].entries()) option.setAttribute("aria-selected", String(index === selected));
      const option = list().children[selected];
      field().setAttribute("aria-activedescendant", option.id);
      option.scrollIntoView({block: "nearest"});
    } else if (event.key === "Enter") {
      event.preventDefault();
      const value = event.target.value.trim();
      const row = rows[selected] || exact(value) || (!validCode(value) && rows[0]);
      if (row) choose(row);
      else if (validCode(value)) { close(); commit(value); }
    }
  });
  document.addEventListener("focusout", (event) => {
    if (event.target !== field() || !active()) return;
    const value = event.target.value.trim();
    const row = exact(value);
    close();
    if (value === focusValue || value === currentSymbol()) return;
    if (row || validCode(value)) commit(row?.symbol || value);
    else if (currentSymbol()) commit(currentSymbol());
  });
  window.addEventListener("aiquant:page-suspended", close);
  return close;
};
