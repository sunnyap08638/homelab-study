let uploadLimit;
const uploadChunkSize = 8 * 1024 * 1024;
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const pendingUploads = new WeakMap();

async function loadUploadLimit() {
  if (uploadLimit !== undefined) return uploadLimit;
  const response = await fetch("/healthz");
  const bytes = Number(response.headers.get("X-Home-Study-Anki-Package-Max-Bytes"));
  if (!response.ok || !Number.isSafeInteger(bytes) || bytes < 1) {
    throw new Error("Couldn’t check the current upload limit. Try again.");
  }
  uploadLimit = bytes;
  const limit = (bytes / 1_000_000_000) + " GB";
  const deckLimit = document.getElementById("deck-file-limit");
  const chatLimit = document.getElementById("chat-file-limit");
  if (deckLimit) deckLimit.textContent = "Anki packages can be up to " + limit + ".";
  if (chatLimit) chatLimit.textContent = "PDF and PowerPoint up to " + limit + ". Photos up to 25 MB.";
  return bytes;
}

async function validateUploadFile(file) {
  const limit = await loadUploadLimit();
  if (!file?.size || file.size > limit) {
    throw new Error("Choose a file of up to " + (limit / 1_000_000_000) + " GB.");
  }
}

async function uploadFile(file, cancel) {
  await validateUploadFile(file);
  let pending = pendingUploads.get(cancel);
  if (pending && pending.file !== file) {
    await api(pending.path + "/cancel", {}).catch(() => {});
    pending = null;
  }
  let offset = 0;
  if (pending) {
    try {
      const job = await api(pending.path);
      if (job.state === "uploading") offset = job.offset;
      else pending = null;
    } catch (error) {
      if (!error.message.includes("expired or was interrupted")) throw error;
      pending = null;
    }
  }
  if (!pending) {
    const { id } = await api("/api/uploads", { size: file.size });
    pending = { file, id, path: "/api/uploads/" + id };
    pendingUploads.set(cancel, pending);
  }
  const { id, path } = pending;
  const controller = new AbortController();
  cancel.onclick = () => controller.abort();
  cancel.hidden = false;
  try {
    let failures = 0;
    while (offset < file.size) {
      const end = Math.min(file.size, offset + uploadChunkSize);
      status.textContent = "Uploading… " + Math.floor(offset / file.size * 100) + "%";
      try {
        const response = await fetch(path + "/chunk?offset=" + offset, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file.slice(offset, end),
          signal: controller.signal
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || "The chunk could not be uploaded.");
        if (!Number.isInteger(result.offset) || result.offset <= offset || result.offset > file.size) {
          throw new Error("The server could not confirm this chunk.");
        }
        offset = result.offset;
        failures = 0;
      } catch (error) {
        if (controller.signal.aborted) throw new Error("Upload canceled.");
        if (++failures >= 4) throw error;
        await pause(failures * 700);
      }
    }
    pendingUploads.delete(cancel);
    return { id, path };
  } catch (error) {
    if (controller.signal.aborted) {
      pendingUploads.delete(cancel);
      await api(path + "/cancel", {}).catch(() => {});
      throw error;
    }
    throw new Error(error.message + " Submit again to resume this upload.");
  } finally {
    cancel.hidden = true;
    cancel.onclick = null;
  }
}

loadUploadLimit().catch(() => {});
