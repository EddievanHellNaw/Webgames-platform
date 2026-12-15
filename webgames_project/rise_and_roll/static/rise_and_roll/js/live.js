(() => {
  const live = () => document.getElementById("rr-live");
  const announcement = document.getElementById("rr-announcement");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let previous;
  let positionTimer;

  function selectTab(root, name, focus = false) {
    for (const tab of root.querySelectorAll("[data-tab]")) {
      const active = tab.dataset.tab === name;
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active && focus) tab.focus();
    }
    for (const panel of root.querySelectorAll("[data-panel]")) {
      panel.hidden = panel.dataset.panel !== name;
    }
  }

  function draftKey(root) {
    return `rr-draft:${location.pathname}:${root.dataset.turn}`;
  }

  function restoreDraft(root) {
    const answer = root.querySelector("#rr-answer");
    if (!answer) return;
    try {
      answer.value = sessionStorage.getItem(draftKey(root)) || "";
    } catch {
      // Storage can be unavailable in private or restricted browsing.
    }
  }

  function initialize(root) {
    const initial = root?.querySelector('[data-tab][aria-selected="true"]');
    if (initial) selectTab(root, initial.dataset.tab);
    if (root) restoreDraft(root);
  }

  document.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-tab]");
    if (!tab) return;
    clearTimeout(positionTimer);
    selectTab(live(), tab.dataset.tab);
  });

  document.addEventListener("keydown", (event) => {
    const tab = event.target.closest("[data-tab]");
    if (!tab || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    clearTimeout(positionTimer);
    const name = { Home: "board", End: "position" }[event.key]
      || (tab.dataset.tab === "board" ? "position" : "board");
    selectTab(live(), name, true);
  });

  document.addEventListener("input", (event) => {
    if (event.target.id !== "rr-answer") return;
    try {
      sessionStorage.setItem(draftKey(live()), event.target.value);
    } catch {
      // An unchanged poll never replaces the form, even without storage.
    }
  });

  function tokenPositions(root) {
    return new Map(Array.from(root.querySelectorAll("[data-token]"), (token) => [
      token.dataset.token, token.getBoundingClientRect(),
    ]));
  }

  function animateTokens(root, before) {
    if (reduced.matches) return;
    for (const token of root.querySelectorAll("[data-token]")) {
      const old = before.get(token.dataset.token);
      const next = token.getBoundingClientRect();
      if (!old?.width || !next.width || !token.animate) continue;
      const x = old.left - next.left;
      const y = old.top - next.top;
      if (x || y) token.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], {
        duration: 330, easing: "ease-out",
      });
    }
  }

  document.body.addEventListener("htmx:beforeSwap", (event) => {
    const root = live();
    if (!root || event.detail.target !== root || !event.detail.shouldSwap) return;
    const fragment = new DOMParser().parseFromString(event.detail.serverResponse, "text/html");
    const next = fragment.getElementById("rr-live");
    if (!next || (next.dataset.version === root.dataset.version && !next.querySelector("[role=alert]"))) {
      event.detail.shouldSwap = false;
      return;
    }
    const active = document.activeElement;
    previous = {
      tab: root.querySelector('[data-tab][aria-selected="true"]')?.dataset.tab,
      focused: root.contains(active),
      focus: active.dataset.focus,
      tokens: tokenPositions(root),
      turn: root.dataset.turn,
      hadAnswer: !!root.querySelector("#rr-answer"),
    };
  });

  document.body.addEventListener("htmx:afterSwap", (event) => {
    const root = live();
    if (!previous || event.detail.target.id !== "rr-live" || !root) return;
    clearTimeout(positionTimer);
    const before = previous;
    previous = null;
    initialize(root);
    const newChallenge = root.querySelector("#rr-answer") && (!before.hadAnswer || before.turn !== root.dataset.turn);
    if (before.tab) selectTab(root, before.tab);
    animateTokens(root, before.tokens);
    const focus = before.focus && root.querySelector(`[data-focus="${CSS.escape(before.focus)}"]`);
    if (focus && !focus.closest("[hidden]")) focus.focus({ preventScroll: true });
    else if (before.focused && !newChallenge) root.querySelector('[data-tab][aria-selected="true"]')?.focus({ preventScroll: true });
    if (newChallenge) {
      root.classList.add("rr-rolling");
      positionTimer = setTimeout(() => selectTab(root, "position", before.focused), reduced.matches ? 0 : 350);
    }
    if (announcement) {
      const text = ["[data-status]", "[data-outcome]", "[data-skip]"].map(selector =>
        root.querySelector(selector)?.textContent.replace(/\s+/g, " ").trim() || ""
      ).filter(Boolean).join(". ");
      if (announcement.textContent !== text) announcement.textContent = text;
    }
    if (before.hadAnswer && !root.querySelector("#rr-answer")) {
      try {
        sessionStorage.removeItem(`rr-draft:${location.pathname}:${before.turn}`);
      } catch {
        // Nothing to remove if storage was unavailable.
      }
    }
  });

  initialize(live());
})();
