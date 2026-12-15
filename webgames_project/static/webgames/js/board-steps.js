// The Rise & Roll hop sequence, shared by boards with different geometries.
window.animateBoardSteps = function (token, positions, fill = "none") {
  const steps = positions.length - 1;
  if (!token.animate || steps < 0 || (!steps && fill === "none")) return;
  const frame = (x, y, progress) => ({
    transform: `translate(${x}px, ${y}px)`,
    offset: progress / Math.max(steps, 1),
  });
  const frames = [frame(positions[0].x, positions[0].y, 0)];
  if (!steps) frames.push(frame(positions[0].x, positions[0].y, 1));
  for (let step = 0; step < steps; step++) {
    const from = positions[step];
    const to = positions[step + 1];
    frames.push(
      frame((from.x + to.x) / 2, (from.y + to.y) / 2 - 10, step + .35),
      frame(to.x, to.y, step + .72),
      frame(to.x, to.y, step + 1),
    );
  }
  return token.animate(frames, {duration: Math.min(steps * 210, 3600), fill});
};
