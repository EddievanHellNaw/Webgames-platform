function arrangeStoryNodes(nodes, edges) {
  const outgoing = new Map([...nodes.keys()].map(id => [id, []]));
  for (const edge of edges) outgoing.get(edge.source).push(edge.target);

  const starts = [...nodes].filter(([, node]) => node.hasAttribute("data-start")).map(([id]) => id);
  const queue = starts.length ? starts : [nodes.keys().next().value];
  const depths = new Map(queue.map(id => [id, 0]));
  for (let index = 0; index < queue.length; index++) {
    const id = queue[index];
    for (const target of outgoing.get(id)) {
      if (depths.has(target)) continue;
      depths.set(target, depths.get(id) + 1);
      queue.push(target);
    }
  }

  const lastLayer = Math.max(...depths.values()) + 1;
  const rows = new Map();
  for (const [id, node] of nodes) {
    const column = (depths.get(id) ?? lastLayer) + 1;
    const row = (rows.get(column) ?? 0) + 1;
    rows.set(column, row);
    node.style.gridColumn = column;
    node.style.gridRow = row;
  }
  return { initial: queue[0], columns: Math.max(...rows.keys()) };
}

function arrow(context, from, to, lane, colors, edge) {
  const forward = to.left > from.right;
  const endX = to.left;
  const endY = to.top + to.height / 2 + lane;
  const startX = forward ? from.right : from.left;
  const startY = from.top + from.height / 2 + lane - (edge.source === edge.target ? 13 : 0);
  context.beginPath();
  context.moveTo(startX, startY);
  if (forward) {
    const middle = (startX + endX) / 2;
    context.bezierCurveTo(middle, startY, middle, endY, endX, endY);
  } else if (edge.source === edge.target) {
    context.bezierCurveTo(startX - 32, startY - 15, endX - 32, endY + 22, endX, endY);
  } else {
    const rail = Math.min(from.top, to.top) - 16 - Math.abs(lane);
    context.lineTo(startX - 16, startY);
    context.lineTo(startX - 16, rail);
    context.lineTo(endX - 16, rail);
    context.lineTo(endX - 16, endY);
    context.lineTo(endX, endY);
  }
  context.strokeStyle = colors.stroke;
  context.lineWidth = colors.width;
  context.setLineDash(edge.kind === "automatic" ? [6, 4] : []);
  context.stroke();
  context.beginPath();
  context.moveTo(endX, endY);
  context.lineTo(endX - 8, endY - 4);
  context.lineTo(endX - 8, endY + 4);
  context.closePath();
  context.fillStyle = colors.stroke;
  context.fill();
}

function drawStoryEdges(canvas, map, nodes, edges, selection, weight) {
  const box = map.getBoundingClientRect();
  if (!box.width || !box.height) return;
  // Bound the backing bitmap for unusually large maps, without shrinking its CSS size.
  const scale = Math.min(window.devicePixelRatio || 1, 4096 / box.width, 4096 / box.height);
  canvas.width = Math.ceil(box.width * scale);
  canvas.height = Math.ceil(box.height * scale);
  const context = canvas.getContext("2d");
  if (!context) return;
  context.scale(scale, scale);
  const styles = getComputedStyle(map);
  const points = new Map([...nodes].map(([id, node]) => {
    const rect = node.getBoundingClientRect();
    return [id, {
      left: rect.left - box.left,
      right: rect.right - box.left,
      top: rect.top - box.top,
      height: rect.height,
    }];
  }));
  const lanes = new Map();
  for (const edge of edges) {
    const key = `${edge.source}:${edge.target}`;
    const index = lanes.get(key) ?? 0;
    lanes.set(key, index + 1);
    const lane = (index % 2 ? -1 : 1) * Math.min(18, Math.ceil(index / 2) * 7);
    const active = weight ? edge.weights.includes(weight) : edge.source === selection;
    const color = styles.getPropertyValue(`--graph-${active ? edge.kind : "line-muted"}`);
    arrow(context, points.get(edge.source), points.get(edge.target), lane, {
      stroke: color.trim(), width: active ? 3 : 1.5,
    }, edge);
  }
}

function setupAdventureGraph(graph) {
  const map = graph.querySelector("[data-graph-map]");
  if (!map) return;
  const viewport = graph.querySelector("[data-graph-viewport]");
  const canvas = map.querySelector("canvas");
  const nodes = new Map([...map.querySelectorAll("[data-node]")].map(node => [node.dataset.node, node]));
  const panels = new Map([...graph.querySelectorAll("[data-station]")].map(panel => [panel.dataset.station, panel]));
  const edges = [...panels].flatMap(([source, panel]) =>
    [...panel.querySelectorAll("[data-edge]")].map(row => ({
      row, source, target: row.dataset.edge,
      kind: row.dataset.kind, weights: row.dataset.weights.split(" "),
    })),
  );
  const { initial, columns } = arrangeStoryNodes(nodes, edges);
  const weight = graph.querySelector("[data-graph-weight]");
  map.style.gridTemplateColumns = `repeat(${columns}, 11rem)`;
  let selected = initial;
  let frame;
  function redraw() {
    cancelAnimationFrame(frame);
    if (graph.open) {
      frame = requestAnimationFrame(() => drawStoryEdges(canvas, map, nodes, edges, selected, weight?.value));
    }
  }

  function selectStation(id) {
    selected = id;
    for (const [key, node] of nodes) node.setAttribute("aria-pressed", String(key === id));
    for (const [key, panel] of panels) panel.hidden = key !== id;
    redraw();
  }

  function traceWeight() {
    const connected = new Set();
    for (const edge of edges) {
      const matches = Boolean(weight.value) && edge.weights.includes(weight.value);
      edge.row.toggleAttribute("data-weight-match", matches);
      if (matches) {
        connected.add(edge.source);
        connected.add(edge.target);
      }
    }
    for (const [id, node] of nodes) node.toggleAttribute("data-weight-match", connected.has(id));
    redraw();
  }

  graph.addEventListener("click", event => {
    const node = event.target.closest("[data-node]");
    if (node) selectStation(node.dataset.node);
    const link = event.target.closest("[data-target]");
    if (link) {
      event.preventDefault();
      const id = link.dataset.target;
      selectStation(id);
      const target = nodes.get(id);
      viewport.scrollTo({
        left: target.offsetLeft - (viewport.clientWidth - target.offsetWidth) / 2,
        top: target.offsetTop - (viewport.clientHeight - target.offsetHeight) / 2,
      });
      panels.get(id).querySelector("h3").focus();
    }
  });
  weight?.addEventListener("change", traceWeight);
  graph.addEventListener("toggle", redraw);
  viewport.hidden = false;
  graph.querySelector("[data-graph-controls]").hidden = false;
  new ResizeObserver(redraw).observe(map);
  selectStation(initial);
}

for (const graph of document.querySelectorAll("[data-adventure-graph]")) setupAdventureGraph(graph);
