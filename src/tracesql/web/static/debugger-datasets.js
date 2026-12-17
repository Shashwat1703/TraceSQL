import { el, miniTable } from "./static-report.js";

function fileContents(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",", 2)[1]);
    reader.onerror = () => reject(new Error("The selected file could not be read."));
    reader.readAsDataURL(file);
  });
}

export function debuggerDatasets(root, { local, edited, changed, post }) {
  const find = selector => root.querySelector(selector);
  const container = find("[data-datasets]");
  const message = find("[data-upload-message]");
  const maxFiles = Number(root.dataset.maxFiles);
  const maxFileBytes = Number(root.dataset.maxFileBytes);
  const maxTotalBytes = Number(root.dataset.maxTotalBytes);
  let datasets = [];
  let relations = [];
  let match = name => name;
  let generation = 0;
  let busy = false;
  let validation;
  const hint = (text, type = "debug-hint") => el("p", text, type);

  function note(text = "") {
    message.textContent = text;
    message.hidden = !text;
  }

  function status(item) {
    const typed = validation?.files?.some(file => match(file.relation) === match(item.relation));
    const bad = validation?.issues?.find(issue => issue.relation && match(issue.relation) === match(item.relation));
    if (item.preview?.issue || bad) return "Invalid CSV";
    if (typed && validation.outcome === "accepted") return "Typed CSV accepted";
    if (item.preview) return local ? "Types require validation" : "Synthetic fixture";
    return busy ? "Inspecting CSV…" : "CSV preview unavailable";
  }

  function updateSourceSummary() {
    const sourceList = find("[data-sources]");
    const mapped = new Set(datasets.filter(item => item.relation).map(item => match(item.relation)));
    const covered = relations.filter(name => mapped.has(match(name))).length;
    find("[data-mapping-count]").textContent = relations.length ? `${covered} / ${relations.length} sources mapped` : "";
    sourceList.replaceChildren(el("strong", "Detected sources"), ...relations.map(name => {
      const chip = el("span", `${name} · ${mapped.has(match(name)) ? "Mapped" : "Missing mapping"}`, "debug-chip");
      chip.classList.toggle("debug-issue-label", !mapped.has(match(name)));
      return chip;
    }));
    if (!relations.length) sourceList.append(el("span", "Enter SQL that reads registered sources.", "debug-hint"));
  }

  function refreshStatuses() {
    updateSourceSummary();
    for (const item of datasets) {
      const row = container.querySelector(`[data-dataset="${item.id}"]`);
      if (row) row.querySelector("[data-file-status]").textContent = status(item);
    }
  }

  function updateMapping(select, item) {
    const names = relations.filter(name => match(name) !== match(item.relation));
    select.replaceChildren(new Option("Choose detected source…", ""));
    if (item.relation) {
      const current = relations.find(name => match(name) === match(item.relation));
      select.append(new Option(current ?? `${item.relation} (not detected)`, item.relation));
    }
    select.append(...names.map(name => new Option(name, name)));
    select.value = item.relation;
  }

  function buildCard(item, expanded) {
    const details = el("details", undefined, "debug-card");
    details.dataset.dataset = item.id;
    details.open = expanded;
    const summary = el("summary");
    const filename = el("strong", item.name);
    const state = el("span", status(item), "debug-meta");
    state.dataset.fileStatus = "";
    const size = new Intl.NumberFormat().format(item.size);
    const rows = item.preview && !item.preview.issue ? ` · ${item.preview.rows.toLocaleString()} rows` : "";
    summary.append(filename, el("span", ` · ${size} bytes${rows} · `, "debug-meta"), state);
    const body = el("div", undefined, "debug-card-body");
    details.append(summary, body);

    if (local) {
      const mappingFields = el("div", undefined, "debug-mapping-fields");
      const mapping = el("select");
      mapping.dataset.mapping = "";
      const label = el("label", "Map to source relation");
      label.append(mapping);
      mappingFields.append(label);
      updateMapping(mapping, item);
      mapping.addEventListener("change", () => {
        item.relation = mapping.value;
        edited();
        refreshStatuses();
        changed();
      });

      const marker = el("input", undefined, "field");
      marker.value = item.marker;
      marker.autocomplete = "off";
      const nullLabel = el("label", "NULL marker");
      nullLabel.append(marker);
      mappingFields.append(nullLabel);
      body.append(mappingFields);
      marker.addEventListener("input", () => {
        item.marker = marker.value;
        edited();
        changed();
      });
    } else {
      body.append(hint(`Source relation · ${item.relation}`));
    }

    if (item.preview?.issue) {
      const { detail, record } = item.preview.issue;
      body.append(hint(detail + (record ? ` Record ${record}.` : ""), "debug-validation-error"));
    }
    const headers = item.preview?.headers ?? [];
    if (headers.length) {
      if (local) {
        const types = el("div", undefined, "debug-assignments");
        for (const [index, name] of headers.entries()) {
          const label = el("label", name);
          const type = el("input", undefined, "field");
          type.setAttribute("list", "debug-column-types");
          type.setAttribute("aria-label", `Type for ${name}`);
          type.autocomplete = "off";
          type.spellcheck = false;
          type.placeholder = "Choose type";
          type.maxLength = 32;
          type.value = item.types[index] || "";
          label.append(type);
          types.append(label);
          type.addEventListener("input", () => {
            item.types[index] = type.value;
            edited();
            changed();
          });
        }
        body.append(types);
      }
      body.append(el("strong", "Data Preview · first 5 rows"));
      const preview = el("div", undefined, "debug-preview");
      preview.tabIndex = 0;
      preview.setAttribute("role", "region");
      preview.setAttribute("aria-label", `Row preview for ${item.name}`);
      preview.append(miniTable(headers.map((header, index) => local ? header :
        `${header} · ${item.types[index] ?? ""}`), item.preview.preview));
      body.append(preview);
    }

    if (local) {
      const controls = el("div", undefined, "debug-card-controls");
      const replace = el("button", "Replace CSV", "button");
      const remove = el("button", "Remove CSV", "button");
      const picker = el("input");
      picker.type = "file";
      picker.accept = ".csv,text/csv";
      picker.hidden = true;
      picker.dataset.replace = "";
      replace.setAttribute("aria-label", `Replace ${item.name}`);
      remove.setAttribute("aria-label", `Remove ${item.name}`);
      replace.onclick = () => picker.click();
      picker.onchange = () => { if (picker.files.length) addFiles(picker.files, item); };
      remove.onclick = () => {
        datasets = datasets.filter(candidate => candidate !== item);
        edited();
        renderCards();
        find("[data-choose]").focus();
        inspect();
      };
      controls.append(replace, remove, picker);
      body.append(controls);
    }
    return details;
  }

  function renderCards() {
    const opened = new Map([...container.querySelectorAll("details")].map(row => [Number(row.dataset.dataset), row.open]));
    container.replaceChildren(...datasets.map((item, index) => buildCard(item, opened.get(item.id) ?? index === 0)));
    if (!datasets.length) container.append(hint(local ? "Choose one CSV per source relation." : "The example’s datasets appear here."));
    if (local && datasets.length) {
      const list = el("datalist");
      list.id = "debug-column-types";
      list.append(...["VARCHAR", "DATE", "DECIMAL(12,2)"].map(kind => new Option(kind)));
      container.append(list);
    }
    updateSourceSummary();
    changed();
  }

  async function inspect() {
    const token = ++generation;
    busy = datasets.length > 0;
    const snapshot = [...datasets];
    note(busy ? "Inspecting CSV headers and rows…" : "");
    refreshStatuses();
    changed();
    if (!busy) return;
    try {
      const files = await Promise.all(snapshot.map(async item => ({ name: item.name, data: await item.contents })));
      if (token !== generation) return;
      const { data } = await post("inspect", { files });
      if (token !== generation) return;
      for (const [index, item] of snapshot.entries()) {
        const preview = data.files[index];
        if (item.headers && JSON.stringify(item.headers) !== JSON.stringify(preview.headers)) item.types = [];
        item.headers = preview.headers;
        item.preview = preview;
        item.data = files[index].data;
      }
      const invalid = snapshot.filter(item => item.preview.issue).length;
      note(invalid ? `${invalid} CSV ${invalid === 1 ? "file needs" : "files need"} attention. Open the dataset for details.` : "");
    } catch (error) {
      if (token !== generation) return;
      for (const item of snapshot) item.preview = null;
      note(error.message);
    } finally {
      if (token === generation) {
        busy = false;
        renderCards();
      }
    }
  }

  let nextId = 0;
  function addFiles(fileList, replacing = null) {
    const selected = [...fileList];
    if (!selected.length) return;
    const retained = datasets.filter(item => item !== replacing);
    if (retained.length + selected.length > maxFiles) return note(`Choose at most ${maxFiles} CSV files.`);
    if (selected.some(file => !file.name.toLowerCase().endsWith(".csv"))) return note("Choose files with a .csv extension.");
    if (selected.some(file => file.size > maxFileBytes)) return note(`Each CSV must be at most ${maxFileBytes / 1048576} MiB.`);
    const total = [...retained, ...selected].reduce((sum, file) => sum + file.size, 0);
    if (total > maxTotalBytes) return note(`CSV files must total at most ${maxTotalBytes / 1048576} MiB.`);
    const added = selected.map(file => ({
      id: replacing?.id ?? ++nextId, name: file.name, size: file.size, contents: fileContents(file),
      relation: replacing?.relation ?? "", marker: replacing?.marker ?? "__NULL__",
      headers: replacing?.headers, types: replacing?.types ?? [], preview: null,
    }));
    datasets = replacing ? datasets.map(item => item === replacing ? added[0] : item) : [...datasets, ...added];
    edited();
    renderCards();
    inspect();
  }

  if (local) {
    const input = find("[data-files]");
    const drop = find("[data-drop]");
    find("[data-choose]").onclick = () => input.click();
    input.onchange = () => { addFiles(input.files); input.value = ""; };
    for (const name of ["dragenter", "dragover", "dragleave", "drop"]) {
      drop.addEventListener(name, event => {
        event.preventDefault();
        drop.classList.toggle("is-dragging", name === "dragenter" || name === "dragover");
        if (name === "drop") addFiles(event.dataTransfer.files);
      });
    }
    for (const name of ["dragover", "drop"]) root.addEventListener(name, event => {
      if (event.dataTransfer.types.includes("Files")) event.preventDefault();
    });
  }

  return {
    get size() { return datasets.length; },
    get busy() { return busy; },
    keys() {
      return datasets.flatMap(item => (item.headers ?? []).flatMap((column, index) =>
        item.relation && item.types[index]?.trim() === "VARCHAR" ? [{
          relation: item.relation, column,
        }] : []));
    },
    problems() {
      if (busy) return ["CSV inspection is in progress."];
      if (!datasets.length) return ["Choose CSV files for the detected sources."];
      if (datasets.some(item => !item.preview || item.preview.issue)) return ["Resolve CSV file issues before validating."];
      if (datasets.some(item => !item.relation || !relations.some(name => match(name) === match(item.relation))))
        return ["Map each CSV to a detected source."];
      const mapped = new Set(datasets.map(item => match(item.relation)));
      const missing = relations.filter(name => !mapped.has(match(name)));
      if (missing.length) return [`Missing CSV mappings for ${missing.join(", ")}.`];
      if (mapped.size !== datasets.length) return ["Map only one CSV to each source."];
      if (datasets.some(item => item.headers.some((_, index) => !item.types[index]?.trim())))
        return ["Declare a type for every CSV column."];
      if (datasets.some(item => !item.marker)) return ["Declare a nonempty NULL marker for every CSV."];
      return [];
    },
    payload() {
      return {
        files: datasets.map(item => ({ name: item.name, data: item.data })),
        sources: datasets.map(item => ({ relation: item.relation, null_marker: item.marker,
          columns: item.headers.map((name, index) => ({ name, type: item.types[index].trim() })),
        })),
      };
    },
    sources(names, key) {
      relations = names;
      match = key;
      for (const item of datasets) {
        const select = container.querySelector(`[data-dataset="${item.id}"] [data-mapping]`);
        if (select) updateMapping(select, item);
      }
      refreshStatuses();
      changed();
    },
    report(ingestion) {
      validation = ingestion;
      refreshStatuses();
    },
    load(example) {
      generation++;
      busy = false;
      validation = null;
      datasets = example.preview.map((preview, index) => {
        const source = example.configuration.sources[index];
        return { id: ++nextId, name: preview.name, size: preview.size, data: example.files?.[index].data,
          contents: example.files?.[index].data, relation: source.relation, marker: source.null_marker,
          headers: preview.headers, preview, types: source.columns.map(column => column.type) };
      });
      note();
      renderCards();
    },
    clear() {
      generation++;
      busy = false;
      validation = null;
      datasets = [];
      note();
      renderCards();
    },
  };
}
