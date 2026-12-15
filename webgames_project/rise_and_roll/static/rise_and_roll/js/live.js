(() => {
  const live = () => document.getElementById("rr-live");
  const announcement = document.getElementById("rr-announcement");
  const specialNotice = '[data-outcome-notice]:not([data-outcome-notice="victory"])';
  let previous;
  let dismissed;

  function draftKey(root) {
    return `rr-draft:${location.pathname}:${root.dataset.turn}`;
  }

  async function showOutcomeNotices(root, selector) {
    for (const notice of root.querySelectorAll(selector)) {
      if (!notice.isConnected || !notice.showModal) return;
      await new Promise(resolve => {
        notice.addEventListener("close", resolve, { once: true });
        notice.showModal();
      });
    }
  }

  function initialize(root, { focus = false } = {}) {
    const dialog = root?.querySelector("#rr-turn-dialog");
    if (!dialog?.showModal) return;
    const boardButton = root.querySelector("[data-open-turn]");
    const closeButton = dialog.querySelector(".rr-dialog-dismiss");
    const key = `${root.dataset.turn}:${dialog.dataset.phase}`;
    dialog.removeAttribute("open");
    closeButton.hidden = false;
    boardButton.onclick = () => dialog.showModal();
    dialog.addEventListener("close", () => {
      if (dialog.isConnected) dismissed = key;
    });

    const answer = dialog.querySelector("#rr-answer");
    if (answer) {
      try {
        answer.value = sessionStorage.getItem(draftKey(root)) || "";
      } catch {
        // Browser storage can be unavailable.
      }
    }
    return () => {
      if (!dialog.isConnected) return;
      boardButton.hidden = false;
      if (dialog.open || dismissed === key) return;
      dialog.showModal();
      if (focus) dialog.querySelector("#rr-turn-title").focus();
    };
  }

  document.addEventListener("input", (event) => {
    if (event.target.id !== "rr-answer") return;
    try {
      sessionStorage.setItem(draftKey(live()), event.target.value);
    } catch {
      // Unchanged poll responses never replace the field.
    }
  });

  function animateDie(root) {
    const die = root.querySelector("[data-die-face]");
    const dialog = die.closest("dialog");
    const title = dialog.querySelector("#rr-turn-title");
    const result = die.textContent;
    const resultTitle = title.textContent;
    let ticks = 0;
    die.textContent = "?";
    title.textContent = "Rolling…";
    dialog.classList.add("rr-roll-enter");
    die.classList.add("is-rolling");
    const cycle = setInterval(() => {
      ticks += 1;
      die.textContent = String(Math.floor(Math.random() * 6) + 1);
      if (ticks < 10) return;
      clearInterval(cycle);
      die.textContent = result;
      title.textContent = resultTitle;
      die.classList.remove("is-rolling");
    }, 60);
  }

  async function animateResolution(root, outcome, start) {
    const token = root.querySelector(`[data-token="${CSS.escape(outcome.dataset.player)}"]`);
    const special = root.querySelector(specialNotice);
    if (!token) {
      if (special) await showOutcomeNotices(root, specialNotice);
      return;
    }
    const destination = Number(token.closest("[data-space]").dataset.space);
    const effectSpace = special ? Number(outcome.dataset.effectSpace) : destination;
    const landing = root.querySelector(`[data-space="${effectSpace}"]`);
    landing?.scrollIntoView({ block: "nearest" });
    token.classList.add("rr-moving-token");
    const approach = animateSteps(root, token, start, effectSpace, "forwards");
    await Promise.allSettled([approach?.finished]);

    if (special && token.isConnected) {
      const tone = special.dataset.outcomeNotice;
      landing?.classList.add(`rr-reveal-${tone}`);
      await Promise.allSettled(landing?.getAnimations?.().map(animation => animation.finished) ?? []);
      await showOutcomeNotices(root, specialNotice);
      landing?.classList.remove(`rr-reveal-${tone}`);
      if (token.isConnected) {
        const effect = animateSteps(root, token, effectSpace, destination);
        approach?.cancel();
        await Promise.allSettled([effect?.finished]);
      }
    }
    approach?.cancel();
    token.classList.remove("rr-moving-token");
    if (!token.isConnected) return;
    const result = special?.dataset.outcomeNotice === "skip" ? "skip" : outcome.dataset.result;
    token.classList.add(`rr-token-${result}`);
    await Promise.allSettled(token.getAnimations?.().map(animation => animation.finished) ?? []);
  }

  function animateSteps(root, token, start, destination, fill = "none") {
    if (start == null || !token.animate) return;
    const landing = token.closest("[data-space]").getBoundingClientRect();
    const steps = Math.abs(destination - start);
    const direction = Math.sign(destination - start);
    const positions = Array.from({ length: steps + 1 }, (_, step) => {
      const space = start + direction * step;
      const cell = root.querySelector(`[data-space="${space}"]`).getBoundingClientRect();
      return { x: cell.left - landing.left, y: cell.top - landing.top };
    });
    const frame = (x, y, progress) => ({
      transform: `translate(${x}px, ${y}px)`,
      offset: progress / Math.max(steps, 1),
    });
    const frames = [frame(positions[0].x, positions[0].y, 0)];
    if (!steps && fill === "none") return;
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
    return token.animate(frames, { duration: Math.min(steps * 210, 3600), fill });
  }

  document.body.addEventListener("htmx:beforeSwap", (event) => {
    const root = live();
    if (!root || event.detail.target !== root || !event.detail.shouldSwap) return;
    if (root.hasAttribute("data-presenting-outcome")) {
      event.detail.shouldSwap = false;
      return;
    }
    const fragment = new DOMParser().parseFromString(event.detail.serverResponse, "text/html");
    const next = fragment.getElementById("rr-live");
    if (!next || (next.dataset.version === root.dataset.version && !next.querySelector("[role=alert]"))) {
      event.detail.shouldSwap = false;
      return;
    }
    const progress = root.querySelector("#rr-vote-progress");
    const nextProgress = next.querySelector("#rr-vote-progress");
    if (progress && nextProgress && root.dataset.turn === next.dataset.turn && !next.querySelector("[role=alert]")) {
      // Keep focus and the live region in place while votes arrive.
      progress.textContent = nextProgress.textContent;
      root.querySelector("progress").value = next.querySelector("progress").value;
      root.dataset.version = next.dataset.version;
      event.detail.shouldSwap = false;
      return;
    }
    const active = document.activeElement;
    const dialog = root.querySelector("#rr-turn-dialog");
    const outcome = next.querySelector("[data-outcome]");
    const resolution = outcome && outcome.dataset.outcome !== root.querySelector("[data-outcome]")?.dataset.outcome;
    const token = resolution && root.querySelector(`[data-token="${CSS.escape(outcome.dataset.player)}"]`);
    previous = {
      focused: root.contains(active),
      focus: active.dataset.focus,
      hadDie: !!dialog?.querySelector("[data-die-face]"),
      turn: root.dataset.turn,
      hadAnswer: !!root.querySelector("#rr-answer"),
      openDetails: Array.from(root.querySelectorAll("details[data-monitor-details][open]"), details => details.dataset.monitorDetails),
      focusedDetails: active.closest("details[data-monitor-details]")?.dataset.monitorDetails,
      resolution,
      start: token ? Number(token.closest("[data-space]").dataset.space) : null,
    };
    if (resolution && dialog?.open) dialog.close();
  });

  document.body.addEventListener("htmx:afterSwap", async (event) => {
    const root = live();
    if (!previous || event.detail.target.id !== "rr-live" || !root) return;
    const before = previous;
    previous = null;
    for (const details of root.querySelectorAll("details[data-monitor-details]")) {
      details.open = before.openDetails.includes(details.dataset.monitorDetails);
    }
    const dialog = root.querySelector("#rr-turn-dialog");
    const newRoll = dialog?.querySelector("[data-die-face]") && (!before.hadDie || before.turn !== root.dataset.turn);
    const openDialog = initialize(root, { focus: true });
    if (before.resolution) {
      const rollButton = root.querySelector("#rr-roll-form button");
      if (rollButton) rollButton.disabled = true;
      root.setAttribute("data-presenting-outcome", "");
      try {
        await animateResolution(root, root.querySelector("[data-outcome]"), before.start);
        await showOutcomeNotices(root, '[data-outcome-notice="victory"]');
      } finally {
        root.removeAttribute("data-presenting-outcome");
        if (rollButton) rollButton.disabled = false;
      }
      if (!root.isConnected) return;
    }
    openDialog?.();

    if (newRoll && dialog.open) animateDie(root);
    const focus = before.focus && root.querySelector(`[data-focus="${CSS.escape(before.focus)}"]`);
    if (focus && (!focus.closest("dialog") || dialog.open)) focus.focus({ preventScroll: true });
    else if (before.focusedDetails) {
      root.querySelector(`details[data-monitor-details="${CSS.escape(before.focusedDetails)}"] > summary`)?.focus({ preventScroll: true });
    }
    else if (before.focused && !dialog?.open) root.querySelector("#rr-trail-heading")?.focus({ preventScroll: true });

    if (announcement) {
      const value = ["[data-status]", "[data-roll-result]", "[data-outcome]", "[data-skip]"].map(selector =>
        root.querySelector(selector)?.textContent.replace(/\s+/g, " ").trim() || ""
      ).filter(Boolean).join(". ");
      if (announcement.textContent !== value) announcement.textContent = value;
    }
    if (before.hadAnswer && !root.querySelector("#rr-answer")) {
      try {
        sessionStorage.removeItem(`rr-draft:${location.pathname}:${before.turn}`);
      } catch {
        // Browser storage can be unavailable.
      }
    }
  });

  const initial = live();
  initialize(initial)?.();
  if (initial) showOutcomeNotices(initial, '[data-outcome-notice="victory"]');
})();
