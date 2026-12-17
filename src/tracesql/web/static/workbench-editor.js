import { EditorState, EditorView, HighlightStyle, MySQL, defaultKeymap, drawSelection,
  highlightActiveLine, history, historyKeymap, keymap, lineNumbers, openSearchPanel, searchKeymap,
  sql, syntaxHighlighting, tags } from "./vendor/workbench.js";
import { editorSearch } from "./editor-search.js";
import { setSqlDiagnostics, sqlDiagnostics } from "./sql-diagnostics.js";

const highlighting = HighlightStyle.define([
  { tag: tags.keyword, class: "sql-keyword" },
  { tag: [tags.string, tags.special(tags.string)], class: "sql-string" },
  { tag: [tags.number, tags.bool, tags.null], class: "sql-number" },
  { tag: tags.comment, class: "sql-comment" },
  { tag: [tags.operator, tags.punctuation], class: "sql-operator" },
]);

export function workbenchEditor(root, layout, { label, onEdit, onSelect, readOnly = false }) {
  const find = selector => root.querySelector(selector);
  const location = find("[data-location]");
  const extensions = [
    EditorView.cspNonce.of(root.dataset.editorNonce), lineNumbers(), drawSelection(),
    highlightActiveLine(), history(), editorSearch(), keymap.of([...searchKeymap, ...defaultKeymap, ...historyKeymap]),
    sql(label === "DuckDB SQL" ? {} : { dialect: MySQL }), syntaxHighlighting(highlighting), sqlDiagnostics,
    EditorView.contentAttributes.of({ "aria-label": label, spellcheck: "false", ...(readOnly ? { tabindex: "0" } : {}) }),
    EditorView.updateListener.of(update => { if (update.docChanged) onEdit?.(); }),
    EditorView.domEventHandlers({ click: (event, view) => {
      if (view.state.selection.main.empty) onSelect?.(view.posAtCoords(event));
    } }),
    EditorState.allowMultipleSelections.of(false), EditorState.readOnly.of(readOnly), EditorView.editable.of(!readOnly),
  ];
  const editor = new EditorView({ parent: find("[data-editor]"), extensions });
  const buffer = () => editor.state.doc.toString();

  function openFind() {
    layout.reveal("editor");
    openSearchPanel(editor);
  }

  find("[data-find]").addEventListener("click", openFind);
  find("[data-copy]").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(buffer());
      location.textContent = "SQL copied.";
    } catch {
      location.textContent = "Clipboard unavailable. Select SQL and use your browser’s copy command.";
    }
  });
  root.addEventListener("keydown", event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || event.key.toLowerCase() !== "f" ||
        layout.expandedPanel !== "dependencies" || event.target.closest("dialog")) return;
    event.preventDefault();
    openFind();
  }, true);

  return {
    editor, buffer, openFind,
    setSource(text) {
      editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: text }, selection: { anchor: 0 } });
      editor.scrollDOM.scrollTo(0, 0);
    },
    reset() { editor.setState(EditorState.create({ extensions })); },
    mark(located) {
      editor.dispatch({ effects: setSqlDiagnostics.of(located
        .filter(({ range }) => range && range.precision !== "statement")
        .map(({ diagnostic, range }) => ({ diagnostic, ...range }))) });
    },
    jump(from, to) {
      layout.reveal("editor");
      editor.dispatch({ selection: { anchor: from, head: to },
        effects: EditorView.scrollIntoView(from, { y: "center" }) });
      editor.focus();
    },
  };
}
