const status = document.getElementById("status");

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The request failed.");
  return result;
}

function node(tag, content) {
  const element = document.createElement(tag);
  if (content !== undefined) element.textContent = content;
  return element;
}

function labeledControl(text, control, className = "") {
  const label = node("label");
  label.className = className;
  label.append(text, control);
  return label;
}

async function loadDeckChoices(select) {
  const current = select.value;
  const decks = await api("/api/decks");
  select.replaceChildren(new Option("Create or name a deck", ""),
    ...decks.map(deck => new Option(deck.name, deck.id)));
  if (decks.some(deck => String(deck.id) === current)) select.value = current;
}

function wireDeckChooser(select, newDeck) {
  const update = () => {
    newDeck.hidden = Boolean(select.value);
    newDeck.querySelector("input").disabled = newDeck.hidden;
  };
  select.addEventListener("change", update);
  update();
}

function selectedDeck(form) {
  const fields = new FormData(form);
  return fields.get("deck") ? { deck: Number(fields.get("deck")) } : { name: fields.get("name") };
}

function studyLink(deck, practice = false) {
  const query = new URLSearchParams();
  if (deck) query.set("deck", deck);
  if (practice) query.set("mode", "practice");
  return query.size ? "/study?" + query : "/study";
}

function showDeckResult(message, id, target = status) {
  const link = node("a", "Open deck");
  link.href = studyLink(id);
  target.replaceChildren(message + " ", link);
}
