let selectedTab = "wh-board-tab";
let autoTurn = "";
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");
const nativeTabFocus = "focusGroup" in HTMLElement.prototype;
const played = new Set();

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
  const challenge = root.querySelector("[data-wh-auto]");
  if (challenge && challenge.dataset.whAuto !== autoTurn) {
    autoTurn = challenge.dataset.whAuto;
    selectedTab = "wh-challenge-tab";
  } else if (!challenge && autoTurn) {
    autoTurn = "";
    selectedTab = "wh-board-tab";
  }
  selectTab(root.querySelector("#" + selectedTab));
}

function animateBoard(root) {
  const board = root.querySelector("[data-wh-movement]");
  if (!board || board.closest("[hidden]") || reduceMotion.matches) return;
  const key = board.dataset.whMovement;
  if (played.has(key) || sessionStorage.getItem("wh-movement") === key) return;
  const start = board.querySelector('[data-wh-coordinate="' + board.dataset.whFrom + '"]');
  const token = board.querySelector('[data-wh-token="' + board.dataset.whCrew + '"]');
  if (!start || !token) return;
  played.add(key);
  sessionStorage.setItem("wh-movement", key);
  const origin = start.getBoundingClientRect();
  const target = token.closest(".wh-cell").getBoundingClientRect();
  token.animate([
    {transform: "translate(" + (origin.left - target.left) + "px," + (origin.top - target.top) + "px)"},
    {transform: "translate(0,0)"},
  ], {duration: 390, easing: "ease-out"});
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
  animateBoard(root);
  const die = root.querySelector("[data-wh-dice]");
  const roll = die && die.dataset.whDice;
  if (roll && !reduceMotion.matches && sessionStorage.getItem("wh-roll") !== roll) {
    sessionStorage.setItem("wh-roll", roll);
    die.animate([{transform: "rotate(-16deg) scale(.85)"}, {transform: "rotate(0) scale(1)"}], 260);
  }
}

document.addEventListener("click", (event) => {
  const tab = event.target.closest(".wh-tabs button");
  if (tab) {
    selectTab(tab);
    animateBoard(tab.closest("#wh-live"));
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
  animateBoard(next.closest("#wh-live"));
});

if (nativeTabFocus) {
  document.addEventListener("focusin", (event) => {
    const tab = event.target.closest(".wh-tabs button");
    if (tab) {
      selectTab(tab);
      animateBoard(tab.closest("#wh-live"));
    }
  });
}

document.addEventListener("change", (event) => {
  if (event.target.id === "wh-destination") syncDestination(event.target.closest("#wh-live"));
});

document.addEventListener("htmx:beforeSwap", (event) => {
  if (event.detail.target.id !== "wh-live") return;
  const next = new DOMParser().parseFromString(event.detail.serverResponse, "text/html").querySelector("#wh-live");
  // Do not replace a live answer field just because a poll returned unchanged state.
  if (!next || next.dataset.whKey === event.detail.target.dataset.whKey) event.detail.shouldSwap = false;
});
document.addEventListener("htmx:afterSettle", (event) => {
  if (event.target.id === "wh-live") setupLive(event.target);
});
setupLive(document.querySelector("#wh-live"));
