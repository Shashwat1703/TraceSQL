import { dagre } from "./vendor/workbench.js";

const WIDTH = 166;
const HEIGHT = 43;
const PAD = 18;

function svgElement(name, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

export function dependencyGraph(viewport, onSelect, workbench, {
  label = "Logical SQL dependencies", markerId = "live-graph-arrow", forward = false,
} = {}) {
  const svg = svgElement("svg", { role: "group", "aria-label": label });
  viewport.append(svg);
  let frame = null;
  let bounds = null;
  let rootNode = null;
  let drag = null;
  let nodes = new Map();
  let paths = [];

  function paint() {
    if (frame) svg.setAttribute("viewBox", [frame.x, frame.y, frame.w, frame.h].join(" "));
  }

  function fit(minimumScale = 0) {
    if (!bounds || !viewport.clientWidth || !viewport.clientHeight) return;
    const scale = Math.max(minimumScale,
      Math.min(1, viewport.clientWidth / bounds.w, viewport.clientHeight / bounds.h));
    const w = viewport.clientWidth / scale;
    const h = viewport.clientHeight / scale;
    const across = (total, size, root) => total <= size ? (total - size) / 2 :
      Math.max(0, Math.min(total - size, (root ?? size / 2) - size / 2));
    const vertical = viewport.dataset.orientation === "TB";
    frame = {
      x: across(bounds.w, w, vertical ? rootNode?.x : forward ? w / 2 : null),
      y: across(bounds.h, h, vertical ? (forward ? h / 2 : null) : rootNode?.y),
      w, h,
    };
    paint();
  }

  function zoom(factor, x = .5, y = .5) {
    if (!frame) return;
    const w = Math.max(viewport.clientWidth / 2, Math.min(bounds.w * 4, frame.w * factor));
    const h = w * frame.h / frame.w;
    frame = { x: frame.x + (frame.w - w) * x, y: frame.y + (frame.h - h) * y, w, h };
    paint();
  }

  function pan(dx, dy) {
    if (!frame) return;
    frame.x += dx * frame.w / viewport.clientWidth;
    frame.y += dy * frame.h / viewport.clientHeight;
    paint();
  }

  viewport.addEventListener("wheel", event => {
    if (!frame || !event.ctrlKey) return;
    event.preventDefault();
    const rect = viewport.getBoundingClientRect();
    zoom(event.deltaY < 0 ? .87 : 1.15, (event.clientX - rect.left) / rect.width,
      (event.clientY - rect.top) / rect.height);
  }, { passive: false });
  viewport.addEventListener("pointerdown", event => {
    if (!frame || event.button !== 0 || event.target.closest(".graph-node")) return;
    drag = event.pointerId;
    viewport.setPointerCapture(drag);
  });
  viewport.addEventListener("pointermove", event => {
    if (event.pointerId === drag) pan(-event.movementX, -event.movementY);
  });
  viewport.addEventListener("lostpointercapture", () => { drag = null; });
  viewport.addEventListener("keydown", event => {
    const direction = { ArrowLeft: [-44, 0], ArrowRight: [44, 0],
      ArrowUp: [0, -44], ArrowDown: [0, 44] }[event.key];
    if (!direction || event.target !== viewport || !frame) return;
    event.preventDefault();
    pan(...direction);
  });
  new ResizeObserver(() => fit(.68)).observe(viewport);
  for (const button of workbench.querySelectorAll("[data-graph-action]")) {
    button.addEventListener("click", () => {
      const action = button.dataset.graphAction;
      if (action === "fit") fit();
      else zoom(action === "in" ? .8 : 1.25);
    });
  }

  function render(items, edges, orientation = "LR") {
    viewport.dataset.orientation = orientation;
    svg.replaceChildren();
    nodes = new Map();
    paths = [];
    frame = bounds = null;
    rootNode = null;
    svg.removeAttribute("viewBox");
    viewport.classList.toggle("graph-empty", !items.length);
    if (!items.length) return;
    const graph = new dagre.graphlib.Graph({ multigraph: true })
      .setGraph({ rankdir: orientation, ranksep: 49, nodesep: 13, edgesep: 7, marginx: PAD, marginy: PAD })
      .setDefaultEdgeLabel(() => ({}));
    for (const item of items) graph.setNode(item.id, { width: WIDTH, height: HEIGHT });
    for (const [index, edge] of edges.entries()) graph.setEdge(edge.source_id, edge.target_id, {}, String(index));
    dagre.layout(graph);

    const marker = svgElement("marker", { id: markerId, class: "graph-arrow", viewBox: "0 0 10 10",
      refX: 9, refY: 5, markerWidth: 6, markerHeight: 6, orient: "auto" });
    marker.append(svgElement("path", { d: "M0,0 L10,5 L0,10 z" }));
    const defs = svgElement("defs");
    defs.append(marker);
    svg.append(defs);
    for (const id of graph.edges()) {
      const edge = edges[Number(id.name)];
      const path = svgElement("polyline", { class: `graph-edge edge-${edge.kind}`,
        points: graph.edge(id).points.map(({ x, y }) => `${x},${y}`).join(" "),
        "data-source": edge.source_id, "data-target": edge.target_id, "data-kind": edge.kind,
        "marker-end": `url(#${markerId})` });
      svg.append(path);
      paths.push({ edge, path });
    }

    for (const item of items) {
      const { x, y } = graph.node(item.id);
      const group = svgElement("g", { class: `graph-node node-${item.type}`, role: "button",
        "data-node-id": item.id, tabindex: 0, "aria-label": `${item.label}, ${item.description}`, "aria-pressed": "false",
        transform: `translate(${x - WIDTH / 2},${y - HEIGHT / 2})` });
      const title = svgElement("title");
      title.textContent = `${item.label} · ${item.description} · ${item.id}`;
      if (item.data?.parent_id) {
        group.setAttribute("data-parent-id", item.data.parent_id);
        title.textContent += ` · Parent ${item.data.parent_id}`;
      }
      if (item.unresolved) group.setAttribute("data-unresolved", "");
      if (item.tone) group.dataset.tone = item.tone;
      const caption = svgElement("text", { x: 10, y: 15, class: "graph-caption" });
      caption.textContent = item.description;
      const name = svgElement("text", { x: 10, y: 32, class: "graph-name" });
      const letters = [...item.label];
      name.textContent = letters.length > 21 ? letters.slice(0, 20).join("") + "…" : item.label;
      group.append(title, svgElement("rect", { width: WIDTH, height: HEIGHT, rx: 6 }), caption, name);
      group.addEventListener("click", () => onSelect(item));
      group.addEventListener("keydown", event => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        onSelect(item);
      });
      group.addEventListener("focus", () => {
        if (frame && (x < frame.x + WIDTH / 2 || x > frame.x + frame.w - WIDTH / 2
            || y < frame.y + HEIGHT / 2 || y > frame.y + frame.h - HEIGHT / 2)) {
          frame.x = x - frame.w / 2;
          frame.y = y - frame.h / 2;
          paint();
        }
      });
      nodes.set(item.id, group);
      svg.append(group);
    }
    bounds = { w: graph.graph().width, h: graph.graph().height };
    const firstRoot = items.find(item => item.type === "root");
    rootNode = firstRoot ? graph.node(firstRoot.id) : null;
    fit(.68);
  }

  function select(key) {
    const connected = new Set();
    for (const { edge, path } of paths) {
      const active = edge.source_id === key || edge.target_id === key;
      path.classList.toggle("graph-connected", active);
      if (active) { connected.add(edge.source_id); connected.add(edge.target_id); }
    }
    for (const [id, node] of nodes) {
      node.setAttribute("aria-pressed", String(id === key));
      node.classList.toggle("graph-connected", connected.has(id));
    }
  }
  return { render, select, fit, zoom };
}
