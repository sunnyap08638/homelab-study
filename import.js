document.getElementById("import-deck").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const fields = new FormData(form);
  const file = document.getElementById("deck-file").files[0];
  const name = fields.get("name").trim();
  const button = form.querySelector("button[type=submit], button:not([type])");
  button.disabled = true;
  let upload;
  try {
    if (file && !file.name.toLowerCase().endsWith(".apkg") && file.size > 64 * 1024 * 1024) {
      throw new Error("Use an Anki .apkg package for decks larger than 64 MiB.");
    }
    upload = await uploadFile(file, form.querySelector(".cancel-upload"));
    await api(upload.path + "/import", { filename: file.name, name });
    status.textContent = "Importing the deck…";
    let result;
    for (let delay = 1000; ; delay = Math.min(5000, delay + 500)) {
      const job = await api(upload.path);
      if (job.state === "done") {
        result = job.result;
        break;
      }
      if (job.state !== "working") throw new Error(job.error || "Import did not finish.");
      await pause(delay);
    }
    form.reset();
    showDeckResult(result.imported + " new cards, " + result.existing + " already in this deck, " +
      result.skipped + " skipped, " + result.missingMedia + " unavailable media files.", result.id);
  } catch (error) {
    if (upload) await api(upload.path + "/cancel", {}).catch(() => {});
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});
