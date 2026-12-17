import { createSelection } from "./selection.js";
import { findingTitle } from "./static-language.js";

for (const title of document.querySelectorAll("[data-static-rule]")) {
  const button = title.querySelector("button");
  (button ?? title).textContent = findingTitle(title.dataset.staticRule);
}

for (const button of document.querySelectorAll("[data-collapse]")) {
  const panel = document.getElementById(button.getAttribute("aria-controls"));
  button.addEventListener("click", () => {
    panel.hidden = button.getAttribute("aria-expanded") === "true";
    button.setAttribute("aria-expanded", String(!panel.hidden));
  });
}

for (const tablist of document.querySelectorAll("[data-tabs]")) {
  const tabs = Array.from(tablist.querySelectorAll('[role="tab"]'));

  function activate(selected) {
    for (const tab of tabs) {
      const active = tab === selected;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      document.getElementById(tab.getAttribute("aria-controls")).hidden = !active;
    }
    tablist.dispatchEvent(new CustomEvent("tracesql:tabchange", { detail: selected }));
  }

  for (const [index, tab] of tabs.entries()) {
    tab.addEventListener("click", () => activate(tab));
    tab.addEventListener("keydown", event => {
      const target = {
        ArrowLeft: (index + tabs.length - 1) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1,
      }[event.key];
      if (target === undefined) return;
      event.preventDefault();
      activate(tabs[target]);
      tabs[target].focus();
    });
  }
}

for (const workbench of document.querySelectorAll("[data-workbench]:not([data-live])")) {
  const selection = createSelection(workbench);
  const controls = [...workbench.querySelectorAll("[data-select-id]")];
  const details = [...workbench.querySelectorAll("[data-detail-id]")];
  const empty = workbench.querySelector("[data-selection-empty]");
  const announcement = workbench.querySelector("[data-selection-announcement]");

  workbench.addEventListener("tracesql:selectionchange", ({ detail: selected }) => {
    for (const button of controls) {
      const { selectKind, selectId } = button.dataset;
      button.setAttribute("aria-pressed", String(selectKind === selected?.kind && selectId === selected.id));
      button.toggleAttribute("data-related", selectKind === "scope" && selectId === selected?.scopeId);
    }
    const active = details.find(item =>
      item.dataset.detailKind === selected?.kind && item.dataset.detailId === selected.id);
    for (const item of details) item.hidden = item !== active;
    empty.hidden = Boolean(active);
    announcement.textContent = active
      ? `Selected evidence: ${active.querySelector("h3").textContent}`
      : "No evidence selected";
  });

  workbench.addEventListener("click", event => {
    const button = event.target.closest("[data-select-id]");
    if (!button) return;
    const { selectKind: kind, selectId: id, scopeId } = button.dataset;
    selection.set(selection.current?.kind === kind && selection.current.id === id
      ? null : { kind, id, scopeId });
  });
}
