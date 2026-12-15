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
  const layers = new Map();
  for (const [id, node] of nodes) {
    const column = (depths.get(id) ?? lastLayer) + 1;
    if (!layers.has(column)) layers.set(column, []);
    layers.get(column).push(node);
  }
  const height = Math.max(...[...layers.values()].map(layer => layer.length));
  for (const [column, layer] of layers) {
    layer.forEach((node, index) => {
      node.style.gridColumn = column;
      node.style.gridRow = height - layer.length + index * 2 + 1;
    });
  }
  return { initial: queue[0], columns: Math.max(...layers.keys()) };
}

function markStoryNodes(nodes) {
  const endings = [...nodes.values()].filter(node => node.dataset.mode === "TERMINAL");
  let index = 0;
  for (const node of nodes.values()) {
    let mark;
    if (node.hasAttribute("data-start")) mark = "S";
    else if (endings.length === 1 && node === endings[0]) mark = "T";
    else {
      // Reserve S and T so the start and a single terminal remain recognizable.
      const letters = "ABCDEFGHIJKLMNOPQRUVWXYZ";
      mark = letters[index] ?? String(index + 1);
      index += 1;
    }
    node.querySelector("[data-node-mark]").textContent = mark;
  }
}

function drawConnection(context, from, to, lane, colors, kind) {
  context.beginPath();
  let endX, endY, angle;
  if (from === to) {
    endX = to.x + to.radius;
    endY = to.y;
    context.moveTo(from.x, from.y - from.radius);
    context.bezierCurveTo(from.x, from.y - 40, endX + 28, endY - 38, endX, endY);
    angle = Math.atan2(38, -28);
  } else {
    angle = Math.atan2(to.y - from.y, to.x - from.x);
    const x = Math.cos(angle);
    const y = Math.sin(angle);
    const startRadius = Math.sqrt(from.radius ** 2 - lane ** 2);
    const endRadius = Math.sqrt(to.radius ** 2 - lane ** 2);
    endX = to.x - x * endRadius - y * lane;
    endY = to.y - y * endRadius + x * lane;
    context.moveTo(from.x + x * startRadius - y * lane, from.y + y * startRadius + x * lane);
    context.lineTo(endX, endY);
  }
  context.strokeStyle = colors.stroke;
  context.lineWidth = colors.width;
  context.setLineDash(kind === "automatic" ? [5, 4] : []);
  context.stroke();
  context.beginPath();
  context.moveTo(endX, endY);
  for (const side of [-0.42, 0.42]) {
    context.lineTo(endX - 8 * Math.cos(angle + side), endY - 8 * Math.sin(angle + side));
  }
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
      x: rect.left - box.left + rect.width / 2,
      y: rect.top - box.top + rect.height / 2,
      radius: rect.width / 2 + 1,
    }];
  }));
  const lanes = new Map();
  const directions = new Set(edges.map(edge => `${edge.source}:${edge.target}`));
  for (const edge of edges) {
    const key = `${edge.source}:${edge.target}`;
    const index = lanes.get(key) ?? 0;
    lanes.set(key, index + 1);
    const reverse = directions.has(`${edge.target}:${edge.source}`);
    const lane = reverse
      ? Math.min(15, 4 + index * 4)
      : (index % 2 ? -1 : 1) * Math.min(15, Math.ceil(index / 2) * 6);
    const active = weight ? edge.weights.includes(weight) : edge.source === selection;
    const color = styles.getPropertyValue(`--graph-${active ? edge.kind : "line-muted"}`);
    drawConnection(context, points.get(edge.source), points.get(edge.target), lane, {
      stroke: color.trim(), width: active ? 2.6 : 1.7,
    }, edge.kind);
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
  markStoryNodes(nodes);
  const weight = graph.querySelector("[data-graph-weight]");
  map.style.setProperty("--graph-columns", columns);
  map.style.gridTemplateColumns = `repeat(${columns}, minmax(0, 1fr))`;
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
