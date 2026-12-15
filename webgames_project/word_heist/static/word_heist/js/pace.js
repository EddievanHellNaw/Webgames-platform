(() => {
  const dialog = document.querySelector("#wh-turn-dialog");
  if (!dialog?.showModal) return;
  const title = dialog.querySelector("#wh-dialog-title");
  const message = dialog.querySelector("#wh-dialog-message");
  const content = dialog.querySelector("#wh-dialog-content");
  const rollAction = dialog.querySelector("#wh-dialog-action");
  const close = dialog.querySelector("#wh-dialog-close");
  const celebration = document.querySelector("#wh-celebration");
  let queue = Promise.resolve();
  let modalRoot;
  let firstUpdate = true;
  let boardPhase;
  const queuedRewards = new Set();

  function focusBoard(root) {
    root.querySelector("#wh-board-tab")?.click();
    const frame = root.querySelector(".wh-board-frame");
    if (!frame) return;
    // Reveal the entire board without adding a scroll animation to the turn.
    if (!root.inert) frame.focus({preventScroll: true});
    frame.scrollIntoView({block: "nearest", inline: "nearest", behavior: "instant"});
  }

  function unseen(key) {
    const stored = "wh-pace:" + key;
    if (sessionStorage.getItem(stored)) return false;
    sessionStorage.setItem(stored, "1");
    return true;
  }

  function popup(root, heading, detail, options = {}) {
    return new Promise(resolve => {
      modalRoot = root;
      title.textContent = heading;
      message.textContent = detail;
      dialog.dataset.whTone = options.tone || "";
      close.textContent = options.question ? "Close" : options.roll ? "Back to board" : "Continue";
      rollAction.hidden = !options.roll;
      rollAction.onclick = options.roll ? () => {
        dialog.close();
        options.roll.form.requestSubmit(options.roll);
      } : null;

      const placeholder = options.question && document.createComment("Word Heist challenge");
      if (options.card) content.append(options.card.content.cloneNode(true));
      if (placeholder) {
        options.question.before(placeholder);
        content.append(options.question);
      }
      dialog.showModal();
      if (options.roll) rollAction.focus();
      if (options.question) content.querySelector("input:not([type=hidden])")?.focus();
      const timer = options.duration && setTimeout(() => dialog.close(), options.duration);
      dialog.addEventListener("close", () => {
        clearTimeout(timer);
        if (placeholder) placeholder.replaceWith(options.question);
        content.replaceChildren();
        modalRoot = null;
        resolve();
      }, {once: true});
    });
  }

  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

  function diceResult(root, value, results) {
    const interval = reducedMotion.matches ? 240 : 50;
    const ticks = reducedMotion.matches ? 3 : 16;
    const done = popup(root, "Rolling…", "", {duration: ticks * interval + 1450});
    const set = document.createElement("div");
    set.className = "wh-popup-dice";
    set.setAttribute("aria-hidden", "true");
    const dice = results.map(() => {
      const die = document.createElement("span");
      die.className = "wh-popup-die is-rolling";
      die.textContent = Math.floor(Math.random() * 6) + 1;
      set.append(die);
      return die;
    });
    content.append(set);
    let tick = 0;
    const shuffle = setInterval(() => {
      tick += 1;
      if (tick >= ticks) {
        clearInterval(shuffle);
        dice.forEach((die, index) => {
          die.classList.remove("is-rolling");
          die.textContent = results[index];
        });
        title.textContent = dice.length > 1 ? `Kept ${value}` : `Rolled a ${value}`;
        if (dice.length > 1) message.textContent = `Rolled ${results.join(" and ")}.`;
        return;
      }
      for (const die of dice) die.textContent = (Number(die.textContent) + Math.floor(Math.random() * 5)) % 6 + 1;
    }, interval);
    done.then(() => clearInterval(shuffle));
    return done;
  }

  function prepareMovement(root) {
    const board = root.querySelector("[data-wh-path]");
    if (!board || !window.animateBoardSteps) return;
    const token = board.querySelector(`[data-wh-token="${board.dataset.whCrew}"]`);
    const landing = token?.closest(".wh-cell").getBoundingClientRect();
    if (!landing) return;
    const positions = board.dataset.whPath.split(" ").map(square => {
      const rect = board.querySelector(`[data-wh-coordinate="${square}"]`).getBoundingClientRect();
      return {x: rect.left - landing.left, y: rect.top - landing.top};
    });
    token.style.transform = `translate(${positions[0].x}px, ${positions[0].y}px)`;
    return () => {
      token.style.removeProperty("transform");
      if (reducedMotion.matches) return;
      return window.animateBoardSteps(token, positions)?.finished.catch(() => {});
    };
  }

  function reward(root, event) {
    const key = event.dataset.whCelebration;
    queuedRewards.delete(key);
    if (!unseen(key)) return;
    const card = root.querySelector(`[data-wh-event-card="${key}"]`);
    if (card) return popup(document.querySelector("#wh-live") || root, card.dataset.whTitle, "", {card, tone: "gold"});
    celebration.dataset.whTone = event.dataset.whTone;
    celebration.textContent = [event.textContent, event.dataset.whMatch, event.dataset.whNotice].filter(Boolean).join(" · ");
    return new Promise(resolve => setTimeout(() => {
      celebration.textContent = "";
      resolve();
    }, 2200));
  }

  async function resolveTurn(root, rewards, student) {
    const outcome = root.querySelector("[data-wh-outcome]");
    const freshOutcome = root.isConnected && outcome && unseen("outcome-" + outcome.dataset.whOutcome);
    if (!freshOutcome && !rewards.length) return;

    if (student && root.isConnected) root.dataset.whResolving = "";
    try {
      if (freshOutcome) {
        const correct = outcome.dataset.whCorrect === "yes";
        let move;
        if (correct) {
          move = prepareMovement(root);
        }
        if (student) root.inert = true;
        await popup(root, correct ? "Correct!" : "Not quite", outcome.textContent.trim(),
          {tone: correct ? "success" : "wrong", duration: correct ? 1450 : 2600});
        if (move && root.isConnected) focusBoard(root);
        if (root.isConnected) await move?.();
      }
      if (student) root.inert = true;
      for (const event of rewards) await reward(root, event);
    } finally {
      if (student) root.inert = false;
      delete root.dataset.whResolving;
      if (freshOutcome && root.isConnected) focusBoard(root);
    }
  }

  async function play(root, rewards) {
    const marker = root.querySelector("[data-wh-turn]");
    if (marker && root.isConnected) {
      const {whTurn, whPhase, whActive} = marker.dataset;
      const nextPhase = `${whTurn}:${whPhase}:${whActive}`;
      if (boardPhase !== nextPhase) {
        boardPhase = nextPhase;
        focusBoard(root);
      }
    }
    await resolveTurn(root, rewards, Boolean(marker));
    if (!root.isConnected || marker?.dataset.whActive !== "yes") return;
    if ("whRefreshPending" in root.dataset) {
      delete root.dataset.whRefreshPending;
      root.dispatchEvent(new CustomEvent("wh:refresh"));
      return;
    }
    const {whTurn: turn, whPhase: phase, whPlayer: player, whDie: die, whDice, whAttempt} = marker.dataset;
    if (unseen("turn-" + turn)) {
      await popup(root, `${player}’s turn`, "", {duration: 1100});
    }
    if (!root.isConnected) return;
    const roll = root.querySelector("[data-wh-roll-action]");
    if (roll && unseen("roll-prompt-" + turn)) {
      await popup(root, "Roll the dice", "Your roll determines how far you can move.", {roll});
    }
    if (!root.isConnected) return;
    if (die && unseen("die-" + turn)) await diceResult(root, die, whDice ? whDice.split(",") : [die]);
    if (!root.isConnected) return;
    const question = root.querySelector("[data-wh-question]");
    if (phase === "answer" && question && unseen("question-" + turn + "-" + whAttempt)) {
      await popup(root, "Your challenge", "", {question});
      if (root.isConnected) root.querySelector("#wh-challenge-tab")?.click();
    }
  }

  document.addEventListener("wh:updated", event => {
    const root = event.target;
    if (modalRoot && !modalRoot.isConnected && dialog.open) dialog.close();
    const rewards = [...root.querySelectorAll("[data-wh-celebration]")].filter(node => {
      const key = node.dataset.whCelebration;
      if (queuedRewards.has(key) || sessionStorage.getItem("wh-pace:" + key)) return false;
      const age = Date.now() / 1000 - Number(node.dataset.whTime);
      const card = root.querySelector(`[data-wh-event-card="${key}"]`);
      if (firstUpdate && !card && age >= 35) {
        unseen(key);
        return false;
      }
      queuedRewards.add(key);
      return true;
    });
    firstUpdate = false;
    queue = queue.then(() => play(root, rewards)).catch(error => console.error(error));
  });
})();
