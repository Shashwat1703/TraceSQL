import { el } from "./static-report.js";

export function workbenchLayout(root, names, onOrientation, config = {}) {
  const key = config.key ?? "tracesql.static.layout.v1";
  const limits = config.limits ?? {
    left: [17, 12, 27, "Structure width"],
    right: [27, 20, 39, "Findings and details width"],
    editor: [54, 35, 75, "Editor height"],
    findings: [54, 30, 75, "Analysis Findings height"],
  };
  const panelIds = Object.keys(names);
  const slots = config.slots ?? {
    left: "structure", centerTop: "editor", centerBottom: "dependencies",
    rightTop: "findings", rightBottom: "details",
  };
  const defaults = { hidden: [], orientation: "LR",
    ...Object.fromEntries(Object.entries(limits).map(([id, [value]]) => [id, value])) };
  let state = { ...defaults };
  let maximized = null;
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (saved && typeof saved === "object") {
      for (const [id, [, min, max]] of Object.entries(limits)) {
        if (Number.isFinite(saved[id])) state[id] = Math.round(Math.max(min, Math.min(max, saved[id])));
      }
      if (Array.isArray(saved.hidden)) state.hidden = panelIds.filter(id => saved.hidden.includes(id));
      if (state.hidden.length === panelIds.length) state.hidden = [];
      if (saved.orientation === "TB") state.orientation = "TB";
    }
  } catch { /* Use defaults when storage is unavailable or invalid. */ }

  const orientation = root.querySelector("[data-orientation]");
  const options = root.querySelector("[data-layout-options]");
  const dimensions = root.querySelector("[data-layout-dimensions]");
  const grid = root.querySelector(".live-grid");
  const toolbar = root.querySelector('[data-open="layout"]');
  const expandButtons = [...root.querySelectorAll("[data-maximize]")].map(button =>
    ({ button, label: button.getAttribute("aria-label"), text: button.textContent }));
  const compact = matchMedia("(max-width: 760px)");
  const checkboxes = new Map();
  const sliders = new Map();
  const handles = new Map();
  for (const id of panelIds) {
    const input = el("input");
    input.type = "checkbox";
    const label = el("label");
    label.append(input, document.createTextNode(names[id]));
    options.append(label);
    checkboxes.set(id, input);
    input.addEventListener("change", () => visibility(id, input.checked));
  }
  for (const [id, [, min, max, title]] of Object.entries(limits)) {
    const input = el("input");
    input.type = "range";
    input.min = min;
    input.max = max;
    const label = el("label", title);
    const value = el("span", undefined, "layout-value");
    label.append(input, value);
    dimensions.append(label);
    sliders.set(id, { input, value });
    input.addEventListener("input", () => setDimension(id, Number(input.value)));
    const handle = grid.querySelector(`[data-resize="${id}"]`);
    handle.tabIndex = 0;
    handle.setAttribute("role", "separator");
    handle.setAttribute("aria-label", title);
    const horizontal = id === "left" || id === "right";
    const axis = horizontal ? "clientX" : "clientY";
    handle.setAttribute("aria-orientation", horizontal ? "vertical" : "horizontal");
    handle.setAttribute("aria-valuemin", min);
    handle.setAttribute("aria-valuemax", max);
    handles.set(id, handle);

    let dragging;
    handle.addEventListener("pointerdown", event => {
      if (!event.isPrimary || event.button !== 0) return;
      const parent = handle.parentElement;
      dragging = { pointer: event.pointerId, start: event[axis], value: state[id],
        size: horizontal ? grid.clientWidth : parent.clientHeight };
      handle.setPointerCapture(event.pointerId);
      grid.classList.add("is-resizing");
      event.preventDefault();
      handle.focus();
    });
    handle.addEventListener("pointermove", event => {
      if (dragging?.pointer !== event.pointerId || !dragging.size) return;
      const travel = (event[axis] - dragging.start) * (id === "right" ? -1 : 1);
      setDimension(id, dragging.value + travel / dragging.size * 100, false);
    });
    handle.addEventListener("lostpointercapture", () => {
      dragging = null;
      grid.classList.remove("is-resizing");
      save();
    });
    handle.addEventListener("keydown", event => {
      const direction = (horizontal ? { ArrowLeft: -1, ArrowRight: 1 } : { ArrowUp: -1, ArrowDown: 1 })[event.key];
      if (!direction && !["Home", "End"].includes(event.key)) return;
      event.preventDefault();
      const step = (event.shiftKey ? 5 : 1) * (id === "right" ? -1 : 1);
      setDimension(id, event.key === "Home" ? min : event.key === "End" ? max : state[id] + direction * step);
    });
  }

  function setDimension(id, value, persist = true) {
    const [, min, max] = limits[id];
    state[id] = Math.round(Math.max(min, Math.min(max, value)));
    apply(persist);
  }
  function save() {
    try { localStorage.setItem(key, JSON.stringify(state)); } catch { /* Session still works. */ }
  }
  function apply(persist = true) {
    const shown = id => !state.hidden.includes(id);
    const center = shown(slots.centerTop) || shown(slots.centerBottom);
    const right = shown(slots.rightTop) || shown(slots.rightBottom);
    const resizable = {
      left: !compact.matches && shown(slots.left) && center,
      right: !compact.matches && right && (center || shown(slots.left)),
      editor: shown(slots.centerTop) && shown(slots.centerBottom),
      findings: shown(slots.rightTop) && shown(slots.rightBottom),
    };
    grid.querySelector(".live-center").hidden = !center;
    grid.querySelector(".live-right").hidden = !right;
    for (const id of panelIds) {
      root.querySelector(`[data-panel="${id}"]`).hidden = !shown(id);
      checkboxes.get(id).checked = shown(id);
      checkboxes.get(id).disabled = shown(id) && state.hidden.length === panelIds.length - 1;
    }
    for (const [id, { input, value }] of sliders) {
      grid.style.setProperty(`--layout-${id}`, `${state[id]}%`);
      input.value = state[id];
      input.disabled = !resizable[id];
      value.textContent = `${state[id]}%`;
      const handle = handles.get(id);
      handle.hidden = !resizable[id] || Boolean(maximized);
      handle.setAttribute("aria-valuenow", state[id]);
    }
    toolbar.querySelector("[data-hidden-count]").hidden = !state.hidden.length;
    toolbar.querySelector("[data-hidden-count]").textContent = `(${state.hidden.length} hidden)`;
    root.querySelector("[data-show-all]").disabled = !state.hidden.length;
    orientation.value = state.orientation;
    if (persist) save();
  }
  function visibility(id, visible) {
    if (!visible && state.hidden.length === panelIds.length - 1 && !state.hidden.includes(id)) {
      apply();
      return;
    }
    state.hidden = visible ? state.hidden.filter(item => item !== id) : [...new Set([...state.hidden, id])];
    if (!visible && maximized === id) maximize(id);
    apply();
  }
  function maximize(id) {
    maximized = maximized === id ? null : id;
    for (const panel of root.querySelectorAll("[data-panel]")) {
      panel.classList.toggle("panel-maximized", panel.dataset.panel === maximized);
    }
    for (const { button, label, text } of expandButtons) {
      const restored = button.dataset.maximize !== maximized;
      button.textContent = restored ? text : "Restore";
      button.setAttribute("aria-label", restored ? label : `Restore ${names[button.dataset.maximize]}`);
      button.setAttribute("aria-expanded", String(!restored));
    }
    apply(false);
  }
  let noticeTimer;
  root.addEventListener("click", event => {
    const toggle = event.target.closest("[data-hide], [data-maximize]");
    if (toggle?.dataset.hide) {
      visibility(toggle.dataset.hide, false);
      if (root.querySelector(`[data-panel="${toggle.dataset.hide}"]`).hidden) {
        toolbar.focus();
        const notice = root.querySelector("[data-layout-notice]");
        notice.textContent = "Restore hidden panels in Layout & Panels.";
        notice.hidden = false;
        clearTimeout(noticeTimer);
        noticeTimer = setTimeout(() => { notice.hidden = true; }, 3000);
      }
    }
    if (toggle?.dataset.maximize) maximize(toggle.dataset.maximize);
  });
  root.addEventListener("keydown", event => {
    if (event.key === "Escape" && maximized && !event.target.closest("dialog")) {
      const id = maximized;
      maximize(id);
      root.querySelector(`[data-maximize="${id}"]`).focus();
    }
  });
  orientation.addEventListener("change", () => {
    state.orientation = orientation.value;
    apply();
    onOrientation(state.orientation);
  });
  root.querySelector("[data-layout-reset]").addEventListener("click", () => {
    state = { ...defaults };
    if (maximized) maximize(maximized);
    apply();
    onOrientation(state.orientation);
  });
  root.querySelector("[data-show-all]").addEventListener("click", () => {
    state.hidden = [];
    apply();
    checkboxes.values().next().value.focus();
  });
  compact.addEventListener("change", () => apply(false));
  apply();
  return {
    get orientation() { return state.orientation; },
    get expandedPanel() { return maximized; },
    reveal(id) {
      if (maximized && maximized !== id) maximize(maximized);
      if (state.hidden.includes(id)) visibility(id, true);
    },
  };
}
