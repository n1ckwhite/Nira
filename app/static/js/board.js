(() => {
  let card;
  let marker;

  function clearMarker() {
    marker?.classList.remove("drop-before", "drop-after", "drop-empty");
    marker = null;
  }

  function finish() {
    clearMarker();
    card?.classList.remove("dragging");
    card = null;
  }

  // Convert the visible gap to a project rank after removing the source card.
  function placement(lane, y) {
    const source = Number(card.dataset.rank);
    const cards = [...lane.querySelectorAll("article")].filter(item => item !== card);
    const next = cards.find(item => {
      const box = item.getBoundingClientRect();
      return y < box.top + box.height / 2;
    });
    const anchor = next || cards.at(-1);
    if (!anchor) return { anchor: lane, style: "drop-empty", rank: source };
    const position = Number(anchor.dataset.rank);
    const unchanged = lane === card.parentElement && (next || null) === card.nextElementSibling;
    const rank = unchanged ? source : position - Number(source < position) + Number(!next);
    return { anchor, style: next ? "drop-before" : "drop-after", rank };
  }

  document.addEventListener("dragstart", event => {
    if (!event.target.matches(".board article[draggable=true]")) return;
    card = event.target;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", card.querySelector("a").textContent);
    card.classList.add("dragging");
  });

  document.addEventListener("dragover", event => {
    if (!card) return;
    clearMarker();
    const lane = event.target.closest(".lane");
    if (!lane) return;
    event.preventDefault();
    event.dataTransfer.dropEffect = "move";
    const board = lane.closest(".board");
    const box = board.getBoundingClientRect();
    if (event.clientX > box.right - 40) board.scrollLeft += 32;
    if (event.clientX < box.left + 40) board.scrollLeft -= 32;
    const hint = placement(lane, event.clientY);
    marker = hint.anchor;
    marker.classList.add(hint.style);
  });

  document.addEventListener("drop", event => {
    if (!card) return;
    event.preventDefault();
    const lane = event.target.closest(".lane");
    if (!lane || card.contains(event.target)) return finish();
    const { rank } = placement(lane, event.clientY);
    const form = card.querySelector("form[data-drop]");
    form.elements.namedItem("target").value = lane.dataset.state;
    form.elements.namedItem("rank").value = rank;
    finish();
    // Only the server response replaces cards, including on conflict.
    form.requestSubmit();
  });

  document.addEventListener("dragend", finish);
  document.addEventListener("htmx:beforeSwap", finish);
})();
