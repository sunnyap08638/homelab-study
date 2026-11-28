const cardParams = new URLSearchParams(location.search);
const cardForm = document.getElementById("card-editor");
const cardDeck = document.getElementById("card-deck");
const destinationPanel = document.getElementById("card-destination");
const cardFront = document.getElementById("card-front");
const cardBack = document.getElementById("card-back");
const saveCard = document.getElementById("save-card");
const newCard = document.getElementById("new-card");
const studyDeck = document.getElementById("study-edited-deck");
const searchCards = document.getElementById("search-cards");
const cardQuery = document.getElementById("card-query");
const cardList = document.getElementById("card-list");
const listStatus = document.getElementById("card-list-status");
const moreCards = document.getElementById("more-cards");
const attachmentPickers = cardAttachmentPickers();
document.getElementById("card-front-media").after(attachmentPickers.front.field);
document.getElementById("card-back-media").after(attachmentPickers.back.field);
let editing;
let afterCard = 0;
let search = "";
let listRequest = 0;

function showEditor(card) {
  editing = card;
  document.getElementById("card-heading").textContent = "Edit card";
  destinationPanel.hidden = true;
  destinationPanel.querySelectorAll("input, select").forEach(control => { control.disabled = true; });
  newCard.hidden = false;
  newCard.href = "/cards?deck=" + card.deck;
  cardFront.value = card.front;
  cardBack.value = card.back;
  cardFront.maxLength = card.html ? 32000 : 500;
  cardBack.maxLength = card.html ? 32000 : 2000;
  attachmentPickers.replace(card.attachments);
  document.getElementById("card-format-help").hidden = !card.html;
  for (const side of ["front", "back"]) {
    const media = document.getElementById("card-" + side + "-media");
    // Only pre-sanitized Anki media tags from the card API are included.
    media.innerHTML = (card[side + "_media"] || []).join("");
  }
  if (card.figure) {
    const image = node("img");
    image.src = "/api/media/" + card.figure;
    image.alt = "Source figure on the answer";
    document.getElementById("card-back-media").append(image);
  }
  saveCard.disabled = false;
}

async function showCards(append = false) {
  const request = ++listRequest;
  const deck = editing?.deck || cardDeck.value;
  if (!append) {
    afterCard = 0;
    cardList.replaceChildren();
  }
  moreCards.hidden = true;
  searchCards.hidden = studyDeck.hidden = !deck;
  if (!deck) {
    listStatus.textContent = "Choose a deck to browse or edit its cards.";
    return;
  }
  studyDeck.href = studyLink(deck);
  listStatus.textContent = "Loading cards…";
  try {
    const query = new URLSearchParams({ after: afterCard, q: search });
    const result = await api("/api/decks/" + deck + "/cards?" + query);
    if (request !== listRequest) return;
    const items = result.cards.map(card => {
      const row = node("li");
      const link = node("a", card.title || "Image card");
      link.className = "deck-title";
      link.href = "/cards?deck=" + deck + "&card=" + card.id;
      if (card.id === editing?.id) link.setAttribute("aria-current", "page");
      row.append(link);
      return row;
    });
    cardList.append(...items);
    if (result.cards.length) afterCard = result.cards.at(-1).id;
    moreCards.hidden = !result.more;
    listStatus.textContent = cardList.childElementCount ? result.name : "No matching cards.";
  } catch (error) {
    if (request === listRequest) listStatus.textContent = error.message;
  }
}

wireDeckChooser(cardDeck, document.getElementById("card-new-deck"));
cardDeck.addEventListener("change", () => {
  cardQuery.value = search = "";
  showCards();
});
searchCards.addEventListener("submit", event => {
  event.preventDefault();
  search = cardQuery.value.trim();
  showCards();
});
moreCards.addEventListener("click", () => showCards(true));

cardForm.addEventListener("submit", async event => {
  event.preventDefault();
  saveCard.disabled = true;
  attachmentPickers.setDisabled(true);
  status.textContent = "";
  const data = { front: cardFront.value, back: cardBack.value };
  const destination = editing ? {} : selectedDeck(cardForm);
  cardFront.readOnly = cardBack.readOnly = true;
  try {
    data.attachments = await attachmentPickers.upload(status);
    if (editing) {
      const card = await api("/api/cards/" + editing.id, { ...data, version: editing.version });
      showEditor(card);
      status.textContent = "Changes saved.";
      await showCards();
    } else {
      const card = await api("/api/cards", { ...data, ...destination });
      attachmentPickers.replace();
      cardFront.value = cardBack.value = "";
      cardFront.focus();
      const link = node("a", "Edit this card");
      link.href = "/cards?deck=" + card.deck + "&card=" + card.id;
      status.replaceChildren("Card created. ", link);
      await loadDeckChoices(cardDeck).catch(() => {});
      if ([...cardDeck.options].some(option => option.value === String(card.deck))) {
        cardDeck.value = card.deck;
        cardDeck.dispatchEvent(new Event("change"));
      }
    }
  } catch (error) {
    status.textContent = error.message;
  } finally {
    cardFront.readOnly = cardBack.readOnly = false;
    attachmentPickers.setDisabled(false);
    saveCard.disabled = false;
  }
});

async function openEditor() {
  const cardId = cardParams.get("card");
  if (cardId) {
    if (!/^\d{1,16}$/.test(cardId)) throw new Error("Choose a valid card.");
    showEditor(await api("/api/cards/" + cardId));
    await showCards();
    return;
  }
  await loadDeckChoices(cardDeck);
  if ([...cardDeck.options].some(option => option.value === cardParams.get("deck"))) {
    cardDeck.value = cardParams.get("deck");
  }
  cardDeck.dispatchEvent(new Event("change"));
  saveCard.disabled = false;
}

openEditor().catch(error => { status.textContent = error.message; });
