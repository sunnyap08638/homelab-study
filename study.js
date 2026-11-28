async function refreshDecks() {
  const deckStatus = document.getElementById("deck-status");
  try {
    const decks = await api("/api/decks");
    const rows = decks.map(({ id, name, count, due }) => deckRow(id, name,
      count.toLocaleString() + (count === 1 ? " card" : " cards") + " · " + due.toLocaleString() + " due"));
    rows.push(deckRow("", "All cards", "Review across your decks and notes"));
    document.getElementById("deck-list").replaceChildren(...rows);
    deckStatus.textContent = decks.length ? "" : "Create or import a deck to add it here.";
  } catch (error) {
    deckStatus.textContent = "Couldn’t load decks. " + error.message;
  }
}

function deckRow(id, name, details) {
  const row = node("li");
  const study = node("a");
  study.className = "deck-title";
  study.href = studyLink(id);
  study.append(node("strong", name), node("span", details));
  const browse = node("a", "Browse");
  browse.href = studyLink(id, true);
  browse.setAttribute("aria-label", "Browse " + name);
  row.append(study, browse);
  if (id) {
    const edit = node("a", "Edit cards");
    edit.href = "/cards?deck=" + id;
    edit.setAttribute("aria-label", "Edit cards in " + name);
    row.append(edit);
  }
  return row;
}

const newDeckButton = document.getElementById("new-deck-button");
const newDeckPanel = document.getElementById("new-deck");
const newDeckForm = document.getElementById("new-deck-form");
const newDeckName = document.getElementById("new-deck-name");
const newDeckStatus = document.getElementById("new-deck-status");

newDeckButton.addEventListener("click", () => {
  newDeckPanel.hidden = !newDeckPanel.hidden;
  newDeckButton.setAttribute("aria-expanded", String(!newDeckPanel.hidden));
  if (!newDeckPanel.hidden) newDeckName.focus();
});

newDeckForm.addEventListener("submit", async event => {
  event.preventDefault();
  const button = newDeckForm.querySelector("button");
  button.disabled = true;
  try {
    const deck = await api("/api/decks", { name: newDeckName.value });
    newDeckForm.reset();
    const link = node("a", "Add a card");
    link.href = "/cards?deck=" + deck.id;
    newDeckStatus.replaceChildren(deck.created ? "Deck created. " : "This deck already exists. ", link);
    await refreshDecks();
  } catch (error) {
    newDeckStatus.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

refreshDecks();
