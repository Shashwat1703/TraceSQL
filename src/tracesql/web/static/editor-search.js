import { EditorView, closeSearchPanel, findNext, findPrevious, getSearchQuery,
  replaceAll, replaceNext, search, SearchQuery, setSearchQuery } from "./vendor/workbench.js";

export function editorSearch() {
  return search({
    createPanel: makePanel,
    scrollToMatch: range => EditorView.scrollIntoView(range, { y: "center" }),
  });
}

function makePanel(view) {
  const dom = document.createElement("form");
  dom.className = "cm-search";
  const field = (label, type = "text") => {
    const input = document.createElement("input");
    input.type = type;
    input.className = type === "text" ? "cm-textfield" : "";
    input.setAttribute("aria-label", label);
    if (type === "checkbox") {
      const wrapper = document.createElement("label");
      wrapper.append(input, " ", label);
      dom.append(wrapper);
    } else {
      input.placeholder = label;
      dom.append(input);
    }
    return input;
  };
  const button = (label, action) => {
    const item = document.createElement("button");
    item.type = "button";
    item.className = "cm-button";
    item.textContent = label;
    item.addEventListener("click", () => action(view));
    dom.append(item);
    return item;
  };
  const term = field("Find SQL");
  term.name = "search";
  term.setAttribute("main-field", "true");
  const previous = button("Previous", findPrevious);
  const next = button("Next", findNext);
  const status = document.createElement("output");
  status.setAttribute("aria-live", "polite");
  dom.append(status);
  const caseSensitive = field("Match case", "checkbox");
  const regexp = field("Regexp", "checkbox");
  const wholeWord = field("Whole word", "checkbox");
  const replace = field("Replace with");
  const one = button("Replace", replaceNext);
  const all = button("Replace All", replaceAll);
  if (view.state.readOnly) for (const control of [replace, one, all]) control.hidden = true;
  button("Close Find", closeSearchPanel);

  function synchronize() {
    const query = getSearchQuery(view.state);
    term.value = query.search;
    replace.value = query.replace;
    caseSensitive.checked = query.caseSensitive;
    regexp.checked = query.regexp;
    wholeWord.checked = query.wholeWord;
  }
  function countMatches() {
    const query = getSearchQuery(view.state);
    let total = 0;
    let current = 0;
    if (query.valid) {
      const cursor = query.getCursor(view.state);
      const selection = view.state.selection.main;
      for (let match = cursor.next(); !match.done; match = cursor.next()) {
        total++;
        if (match.value.from === selection.from && match.value.to === selection.to) current = total;
      }
    }
    status.textContent = !query.search ? "Enter a search term" :
      !query.valid ? "Invalid regular expression" :
      total ? (current ? `${current} of ${total}` : `${total} matches`) : "No matches";
    for (const item of [previous, next, one, all]) item.disabled = !total;
  }
  dom.addEventListener("input", event => {
    const query = new SearchQuery({ search: term.value, replace: replace.value,
      caseSensitive: caseSensitive.checked, regexp: regexp.checked, wholeWord: wholeWord.checked, literal: true });
    const effects = [setSearchQuery.of(query)];
    const first = event.target !== replace && query.valid ? query.getCursor(view.state).next() : null;
    const selection = first && !first.done ? { anchor: first.value.from, head: first.value.to } : undefined;
    if (selection) effects.push(EditorView.scrollIntoView(selection.anchor, { y: "center" }));
    view.dispatch({ effects, selection });
  });
  dom.addEventListener("submit", event => event.preventDefault());
  dom.addEventListener("keydown", event => {
    if (event.key === "Escape") {
      event.stopPropagation();
      event.preventDefault();
      closeSearchPanel(view);
    } else if (event.key === "Enter" && (event.target === term || event.target === replace)) {
      event.preventDefault();
      event.stopPropagation();
      const action = event.target === replace ? replaceNext : event.shiftKey ? findPrevious : findNext;
      action(view);
    }
  });
  synchronize();
  countMatches();
  return {
    dom,
    mount() {
      term.focus();
      term.select();
    },
    update(update) {
      if (update.transactions.some(transaction => transaction.effects.some(effect => effect.is(setSearchQuery)))) synchronize();
      if (update.docChanged || update.selectionSet || update.transactions.length) countMatches();
    },
  };
}
