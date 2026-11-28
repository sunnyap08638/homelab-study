const chatForm = document.getElementById("chat-form");
const chatSave = document.getElementById("chat-save");
const chatDrafts = document.getElementById("chat-drafts");
const draftStatus = document.getElementById("draft-status");
const chatFile = document.getElementById("chat-file");
const chatPages = document.getElementById("chat-pages");
const visualsInput = document.getElementById("chat-visuals");
const previewButton = document.getElementById("preview-document");
const previewGrid = document.getElementById("source-previews");
const previousPreview = document.getElementById("preview-previous");
const nextPreview = document.getElementById("preview-next");
const previewDialog = document.getElementById("preview-dialog");
const chatDeck = document.getElementById("chat-deck");
const selectedPages = new Set();
let documentUpload;
let previewStart = 1;
let previewCount = 0;
let chatBusy = false;
const chatPicker = document.getElementById("chat-draft-picker");
const chatSet = document.getElementById("chat-draft-set");
const clearChat = document.getElementById("clear-chat-drafts");
const chatButtons = [
  chatForm.querySelector("button[type=submit], button:not([type])"),
  chatSave.querySelector("button"),
  clearChat,
  chatSet
];
let activeChatBatch = "";
const draftAttachments = new Map();

function setChatBusy(busy) {
  chatBusy = busy;
  chatButtons.forEach(control => { control.disabled = busy; });
  chatFile.disabled = previewButton.disabled = visualsInput.disabled = busy;
  previewGrid.querySelectorAll("input").forEach(control => { control.disabled = busy; });
  chatDrafts.querySelectorAll("textarea").forEach(control => { control.readOnly = busy; });
  chatDrafts.querySelectorAll("input[type=checkbox]").forEach(control => { control.disabled = busy; });
  for (const picker of draftAttachments.values()) picker.setDisabled(busy);
  updateSelection();
}

function displayChatDrafts(cards) {
  for (const picker of draftAttachments.values()) picker.replace();
  draftAttachments.clear();
  chatDrafts.replaceChildren(...cards.map((card, index) => {
    const article = node("article");
    article.dataset.draftId = card.id;
    const selected = node("input");
    selected.type = "checkbox";
    selected.checked = true;
    selected.className = "draft-selected";
    const front = node("textarea");
    front.value = card.front;
    front.rows = 2;
    front.maxLength = 500;
    const back = node("textarea");
    back.value = card.back;
    back.rows = 2;
    back.maxLength = 2000;
    const picker = cardAttachmentPickers();
    draftAttachments.set(card.id, picker);
    article.append(labeledControl("Save card " + (index + 1), selected, "checkbox-label"),
      labeledControl("Question", front), picker.front.field,
      labeledControl("Answer", back), picker.back.field);
    if (card.figure) {
      const figure = node("img");
      figure.className = "draft-figure";
      figure.src = "/api/chat/drafts/" + activeChatBatch + "/figure/" + card.id;
      figure.alt = "Suggested source figure";
      const keep = node("input");
      keep.type = "checkbox";
      keep.className = "draft-keep-figure";
      keep.checked = true;
      article.append(figure, labeledControl("Keep figure on the answer", keep, "checkbox-label"));
    }
    return article;
  }));
  chatSave.hidden = cards.length === 0;
  document.getElementById("no-drafts").hidden = cards.length > 0;
}

function currentChatDrafts(selectedOnly = false) {
  return Array.from(chatDrafts.querySelectorAll("article"))
    .filter(article => !selectedOnly || article.querySelector(".draft-selected").checked)
    .map(article => {
      const [front, back] = article.querySelectorAll("textarea");
      return { id: Number(article.dataset.draftId), front: front.value, back: back.value,
        figure: article.querySelector(".draft-keep-figure")?.checked === true };
    });
}

async function openChatBatch(batch) {
  const cards = batch ? await api("/api/chat/drafts/" + batch) : [];
  activeChatBatch = batch;
  displayChatDrafts(cards);
}

async function refreshChatBatches({ keepOpenDrafts = false } = {}) {
  const sets = await api("/api/chat/drafts");
  chatSet.replaceChildren(...sets.map(item => {
    const timestamp = new Date(item.created * 1000).toLocaleString();
    return new Option(timestamp + " · " + item.count + (item.count === 1 ? " draft" : " drafts"), item.batch);
  }));
  chatPicker.hidden = sets.length === 0;
  chatSet.value = sets.some(item => item.batch === activeChatBatch) ? activeChatBatch : (sets[0]?.batch || "");
  if (keepOpenDrafts && chatSet.value === activeChatBatch) return;
  await openChatBatch(chatSet.value);
}

chatSet.addEventListener("change", async () => {
  setChatBusy(true);
  try {
    await openChatBatch(chatSet.value);
  } catch (error) {
    chatSet.value = activeChatBatch;
    status.textContent = error.message;
  } finally {
    setChatBusy(false);
  }
});

function updateChatFileOptions() {
  const suffix = fileSuffix();
  chatPages.hidden = suffix !== ".pptx" && suffix !== ".pdf";
  document.getElementById("preview-help").textContent = suffix === ".pptx"
    ? "PowerPoint previews show slide text and the first supported embedded image. Export to PDF for the full layout."
    : "Select pages from the previews. Turn on figures or handwriting to let Mneme read the page as an image.";
}

function fileSuffix() {
  return (chatFile.files[0]?.name.toLowerCase().match(/\.[^.]+$/) || [""])[0];
}

function updateSelection() {
  const unit = fileSuffix() === ".pptx" ? "slides" : "pages";
  const limit = visualsInput.checked ? 2 : 6;
  const numbers = [...selectedPages].sort((a, b) => a - b);
  document.getElementById("source-selection").textContent = numbers.length
    ? "Selected " + unit + " " + numbers.join(", ") + " (" + numbers.length + " of " + limit + ")."
    : "Select up to " + limit + " " + unit + ".";
  previousPreview.disabled = chatBusy || previewStart <= 1;
  nextPreview.disabled = chatBusy || previewStart + 6 > previewCount;
}

function showPreviews({ count, items }, start) {
  previewCount = count;
  previewStart = start;
  const unit = fileSuffix() === ".pptx" ? "Slide " : "Page ";
  previewGrid.replaceChildren(...items.map(item => {
    const preview = node("div");
    preview.className = "source-preview";
    const choice = node("input");
    choice.type = "checkbox";
    choice.checked = selectedPages.has(item.number);
    choice.addEventListener("change", () => {
      if (!choice.checked) selectedPages.delete(item.number);
      else if (selectedPages.size < (visualsInput.checked ? 2 : 6)) selectedPages.add(item.number);
      else choice.checked = false;
      updateSelection();
    });
    const detail = node("div");
    if (item.image) {
      const image = node("img");
      image.src = "data:image/jpeg;base64," + item.image;
      image.alt = unit + item.number + " preview";
      detail.append(image);
    }
    if (item.text) detail.append(node("p", item.text));
    if (!detail.childElementCount) detail.append(node("p", "No text or supported image."));
    const open = node("button", "View " + unit.toLowerCase() + item.number);
    open.type = "button";
    open.addEventListener("click", () => {
      document.getElementById("preview-detail").replaceChildren(node("h3", unit + item.number), detail.cloneNode(true));
      previewDialog.showModal();
    });
    preview.append(labeledControl(unit + item.number, choice, "checkbox-label"), detail, open);
    return preview;
  }));
  document.getElementById("preview-nav").hidden = count <= 6;
  document.getElementById("preview-position").textContent = start + "–" + Math.min(start + 5, count) + " of " + count;
}

async function previewDocument(start) {
  setChatBusy(true);
  status.textContent = "Preparing previews…";
  try {
    documentUpload ||= await uploadFile(chatFile.files[0], chatForm.querySelector(".cancel-upload"));
    const result = await api(documentUpload.path + "/preview", { suffix: fileSuffix(), start });
    showPreviews(result, start);
    status.textContent = "";
  } catch (error) {
    if (error.message.includes("expired or was interrupted")) documentUpload = null;
    status.textContent = error.message;
  } finally {
    setChatBusy(false);
  }
}

function resetPreview() {
  if (documentUpload) api(documentUpload.path + "/cancel", {}).catch(() => {});
  documentUpload = null;
  selectedPages.clear();
  previewGrid.replaceChildren();
  previewStart = 1;
  previewCount = 0;
  document.getElementById("preview-nav").hidden = true;
  updateChatFileOptions();
  updateSelection();
}

chatFile.addEventListener("change", resetPreview);
previewButton.addEventListener("click", () => previewDocument(1));
previousPreview.addEventListener("click", () => previewDocument(previewStart - 6));
nextPreview.addEventListener("click", () => previewDocument(previewStart + 6));
document.getElementById("close-preview").addEventListener("click", () => previewDialog.close());
visualsInput.addEventListener("change", () => {
  if (visualsInput.checked && selectedPages.size > 2) {
    visualsInput.checked = false;
    status.textContent = "Narrow your selection to two pages or slides before enabling figures.";
  }
  updateSelection();
});
clearChat.addEventListener("click", async () => {
  if (!activeChatBatch) return;
  setChatBusy(true);
  try {
    await api("/api/chat/drafts/" + activeChatBatch + "/discard", {});
    await refreshChatBatches();
    draftStatus.textContent = "Draft set cleared.";
  } catch (error) {
    status.textContent = error.message;
  } finally {
    setChatBusy(false);
  }
});

chatForm.addEventListener("submit", async event => {
  event.preventDefault();
  const fields = new FormData(chatForm);
  const file = chatFile.files[0];
  const data = { directions: fields.get("directions"), source: fields.get("source").trim() };
  setChatBusy(true);
  let upload;
  let textClipped = false;
  try {
    if (file?.size) {
      await validateUploadFile(file);
      if (data.source) throw new Error("Use one temporary source per message.");
      const suffix = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
      const documentFile = suffix === ".pdf" || suffix === ".pptx";
      const photo = [".jpg", ".jpeg", ".png"].includes(suffix);
      if (documentFile) {
        if (!selectedPages.size) throw new Error("Preview the document and select the pages or slides to use.");
        data.selection = [...selectedPages];
        data.visuals = visualsInput.checked;
      }
      if (documentFile || photo) {
        if (photo && file.size > 25_000_000) throw new Error("Choose a photo of up to 25 MB.");
        upload = (documentFile && documentUpload) || await uploadFile(file, chatForm.querySelector(".cancel-upload"));
        data.upload = upload.id;
        data.suffix = suffix;
        documentUpload = null;
      } else if (suffix === ".txt" || suffix === ".md") {
        // Read only the small excerpt needed for generation, even when the file is very large.
        const prefix = file.slice(0, 3501 * 4);
        const characters = Array.from((await prefix.text()).trimStart());
        data.source = characters.slice(0, 3500).join("");
        textClipped = prefix.size < file.size || characters.length > 3500;
        if (!data.source.trim()) throw new Error("The beginning of this file has no readable text. Paste an excerpt.");
      } else {
        throw new Error("Choose a PDF, PowerPoint, JPEG, PNG, Markdown, or text file.");
      }
    }
    if (!data.source && !data.upload) {
      data.drafts = currentChatDrafts().filter(card => card.front.trim() && card.back.trim());
    }
    status.textContent = "Generating draft cards…";
    const result = await api("/api/chat/drafts", data);
    if (!result.cards.length) {
      status.textContent = "No cards were generated. " + (file?.name.toLowerCase().endsWith(".pptx")
        ? "Try a range with definitions or worked examples. The first slides may just be a title and outline."
        : "Try a section with more detail or give more specific directions.");
      return;
    }
    chatForm.reset();
    resetPreview();
    if (result.batch) {
      activeChatBatch = result.batch;
      displayChatDrafts(result.cards);
      await refreshChatBatches({ keepOpenDrafts: true });
    }
    const message = result.cards.length + (result.cards.length === 1 ? " draft saved for review." : " drafts saved for review.") +
      (result.clipped || textClipped ? " Used the first 3,500 characters of the source." : "");
    const reviewLink = node("a", "Review drafts");
    reviewLink.href = "#draft-review";
    status.replaceChildren(message + " ", reviewLink);
  } catch (error) {
    if (upload) await api(upload.path + "/cancel", {}).catch(() => {});
    status.textContent = error.message;
  } finally {
    setChatBusy(false);
  }
});

chatSave.addEventListener("submit", async event => {
  event.preventDefault();
  setChatBusy(true);
  try {
    const selected = currentChatDrafts(true);
    if (!selected.length) throw new Error("Select at least one card to save.");
    const destination = selectedDeck(chatSave);
    for (const card of selected) {
      card.attachments = await draftAttachments.get(card.id).upload(draftStatus);
    }
    const result = await api("/api/chat/save", {
      ...destination, batch: activeChatBatch,
      ids: selected.map(card => card.id), cards: selected
    });
    const savedIds = new Set(selected.map(card => card.id));
    chatDrafts.querySelectorAll("article").forEach(article => {
      const id = Number(article.dataset.draftId);
      if (savedIds.has(id)) {
        draftAttachments.get(id).replace();
        draftAttachments.delete(id);
        article.remove();
      }
    });
    chatSave.hidden = chatDrafts.childElementCount === 0;
    document.getElementById("no-drafts").hidden = !chatSave.hidden;
    showDeckResult(selected.length + (selected.length === 1 ? " card saved." : " cards saved."), result.id, draftStatus);
    await refreshChatBatches({ keepOpenDrafts: !chatSave.hidden });
    await loadDeckChoices(chatDeck).catch(() => {});
  } catch (error) {
    draftStatus.textContent = error.message;
  } finally {
    setChatBusy(false);
  }
});

wireDeckChooser(chatDeck, document.getElementById("chat-new-deck"));
loadDeckChoices(chatDeck).catch(error => { draftStatus.textContent = error.message; });

setChatBusy(true);
refreshChatBatches().catch(error => { status.textContent = error.message; }).finally(() => setChatBusy(false));

const startSession = document.getElementById("start-generation-session");
const endSession = document.getElementById("end-generation-session");
const sessionStatus = document.getElementById("generation-session-status");
let changingSession = false;
let sessionChange = 0;

function showSession({ state, seconds }) {
  const minutes = Math.max(1, Math.ceil(seconds / 60));
  const messages = {
    offline: "Worker is offline.",
    busy: "Worker is starting or generating cards.",
    idle: "Worker is on and will shut down after its short idle window.",
    active: "Session is active. About " + minutes + " min until automatic shutdown.",
    stopping: "Windows is shutting down.",
    unmanaged: "Worker is on outside a Mneme session.",
    unavailable: "Generation session controls are unavailable on this worker."
  };
  const message = messages[state] || messages.unavailable;
  if (sessionStatus.textContent !== message) sessionStatus.textContent = message;
  sessionStatus.dataset.state = state;
  startSession.disabled = state !== "offline" && state !== "idle";
  endSession.disabled = state !== "active" && state !== "idle";
}

async function refreshSession() {
  if (changingSession) return;
  const version = sessionChange;
  try {
    const state = await api("/api/generation-session");
    if (version === sessionChange) showSession(state);
  } catch {
    if (version === sessionChange) showSession({ state: "unavailable" });
  }
}

async function changeSession(action) {
  changingSession = true;
  sessionChange++;
  startSession.disabled = endSession.disabled = true;
  sessionStatus.textContent = action === "start" ? "Starting the worker. This can take a minute…" : "Ending the session…";
  try {
    showSession(await api("/api/generation-session/" + action, {}));
  } catch (error) {
    status.textContent = error.message;
    changingSession = false;
    await refreshSession();
  } finally {
    changingSession = false;
  }
}

startSession.addEventListener("click", () => changeSession("start"));
endSession.addEventListener("click", () => changeSession("end"));
refreshSession();
setInterval(() => {
  if (!document.hidden) refreshSession();
}, 10000);
