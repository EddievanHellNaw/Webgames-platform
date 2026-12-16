let selectedTab = "wh-board-tab";
const nativeTabFocus = "focusGroup" in HTMLElement.prototype;
const invalidLiveResponses = new WeakSet();

function selectTab(tab, focus = false) {
  selectedTab = tab.id;
  const root = tab.closest("#wh-live");
  for (const button of root.querySelectorAll(".wh-tabs button")) {
    const active = button === tab;
    button.setAttribute("aria-selected", String(active));
    button.toggleAttribute("focusgroupstart", active);
    if (!nativeTabFocus) button.tabIndex = active ? 0 : -1;
    const panel = root.querySelector("#" + button.dataset.whTarget);
    panel.hidden = !active;
    panel.tabIndex = active ? 0 : -1;
  }
  if (focus) tab.focus();
}

function setupTabs(root) {
  const tabs = root.querySelector(".wh-tabs");
  if (!tabs) return;
  tabs.hidden = false;
  tabs.setAttribute("role", "tablist");
  for (const tab of tabs.querySelectorAll("button")) {
    tab.setAttribute("role", "tab");
    const panel = root.querySelector("#" + tab.dataset.whTarget);
    panel.setAttribute("role", "tabpanel");
    panel.setAttribute("aria-labelledby", tab.id);
  }
  selectTab(root.querySelector("#" + selectedTab));
}

function syncDestination(root) {
  const select = root.querySelector("#wh-destination");
  if (!select) return;
  for (const square of root.querySelectorAll("[data-wh-square]")) {
    square.hidden = false;
    square.setAttribute("aria-pressed", String(square.dataset.whSquare === select.value));
  }
}

function setupLive(root) {
  if (!root) return;
  setupTabs(root);
  syncDestination(root);
  root.dispatchEvent(new CustomEvent("wh:updated", {bubbles: true}));
}

document.addEventListener("click", (event) => {
  const tab = event.target.closest(".wh-tabs button");
  if (tab) {
    selectTab(tab);
  }
  const square = event.target.closest("[data-wh-square]");
  if (square) {
    const root = square.closest("#wh-live");
    root.querySelector("#wh-destination").value = square.dataset.whSquare;
    syncDestination(root);
  }
});

document.addEventListener("keydown", (event) => {
  const tab = event.target.closest(".wh-tabs button");
  if (!tab || nativeTabFocus || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  const tabs = [...tab.parentElement.querySelectorAll("button")];
  const next = event.key === "Home" ? tabs[0] : event.key === "End" ? tabs.at(-1) : tabs.find((button) => button !== tab);
  selectTab(next, true);
});

if (nativeTabFocus) {
  document.addEventListener("focusin", (event) => {
    const tab = event.target.closest(".wh-tabs button");
    if (tab) {
      selectTab(tab);
    }
  });
}

document.addEventListener("change", (event) => {
  if (event.target.id === "wh-destination") syncDestination(event.target.closest("#wh-live"));
});

document.addEventListener("htmx:beforeSwap", (event) => {
  if (event.detail.target.id !== "wh-live") return;
  const next = new DOMParser().parseFromString(event.detail.serverResponse, "text/html").querySelector("#wh-live");
  if (!next && event.detail.xhr) invalidLiveResponses.add(event.detail.xhr);
  // Do not replace a live answer field just because a poll returned unchanged state.
  if (!next || next.dataset.whKey === event.detail.target.dataset.whKey) {
    event.detail.shouldSwap = false;
    return;
  }
  // Keep the token and its board mounted until feedback, movement and rewards finish.
  if ("whResolving" in event.detail.target.dataset) {
    event.detail.target.dataset.whRefreshPending = "";
    event.detail.shouldSwap = false;
    return;
  }
  const openDetails = [...event.detail.target.querySelectorAll("details[data-wh-keep-open][open]")];
  if (openDetails.length) {
    for (const current of openDetails) {
      const replacement = next.querySelector("#" + CSS.escape(current.id));
      if (replacement) replacement.open = true;
    }
    event.detail.serverResponse = next.outerHTML;
  }
});
document.addEventListener("htmx:afterSettle", (event) => {
  if (event.target.id === "wh-live") setupLive(event.target);
});
document.addEventListener("htmx:afterRequest", (event) => {
  if (event.detail.elt?.id !== "wh-live") return;
  const notice = document.querySelector("#wh-connection");
  if (notice) notice.hidden = event.detail.successful && !invalidLiveResponses.has(event.detail.xhr);
});
document.addEventListener("submit", (event) => {
  if (!event.target.closest(".wh-shell")) return;
  const message = event.submitter?.dataset.whConfirm;
  if (message && !window.confirm(message)) event.preventDefault();
});
setupLive(document.querySelector("#wh-live"));
