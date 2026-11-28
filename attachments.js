const attachmentLimits = { image: 8_000_000, video: 25_000_000 };
const attachmentExtensions = /\.(jpe?g|png|webp|mp4)$/i;
const cardSides = { front: "question", back: "answer" };

function attachmentElement(item, label) {
  const video = item.mime === "video/mp4";
  const media = node(video ? "video" : "img");
  media.src = item.url || "/api/card-media/" + item.digest;
  if (video) {
    media.controls = true;
    media.playsInline = true;
    media.preload = "none";
    media.setAttribute("aria-label", label);
  } else {
    media.alt = label;
  }
  return media;
}

function attachmentPicker(side) {
  const field = node("div");
  field.className = "attachment-picker";
  const input = node("input");
  input.type = "file";
  input.multiple = true;
  input.accept = ".jpg,.jpeg,.png,.webp,.mp4";
  const message = node("p");
  message.className = "field-help";
  message.setAttribute("role", "status");
  const list = node("ul");
  list.className = "attachment-list";
  let entries = [];
  let disabled = false;

  function render() {
    input.disabled = disabled;
    list.replaceChildren(...entries.map((item, index) => {
      const row = node("li");
      const label = item.file?.name || (item.mime === "video/mp4" ? "MP4 clip" : "Image") + " " + (index + 1);
      const remove = node("button", "Remove");
      remove.type = "button";
      remove.disabled = disabled;
      remove.setAttribute("aria-label", "Remove " + label);
      remove.addEventListener("click", () => {
        if (item.url) URL.revokeObjectURL(item.url);
        entries.splice(index, 1);
        message.textContent = "";
        render();
        input.focus();
      });
      row.append(attachmentElement(item, label), node("span", label), remove);
      return row;
    }));
  }

  input.addEventListener("change", () => {
    const rejected = [];
    for (const file of input.files) {
      const type = file.name.match(attachmentExtensions);
      const kind = type?.[1].toLowerCase() === "mp4" ? "video" : "image";
      if (!type || !file.size || file.size > attachmentLimits[kind]) {
        rejected.push(file.name);
      } else if (entries.length === 3) {
        message.textContent = "Choose up to three files for this side.";
        break;
      } else {
        entries.push({ file, kind, mime: kind === "video" ? "video/mp4" : file.type, url: URL.createObjectURL(file) });
        message.textContent = "";
      }
    }
    if (rejected.length) message.textContent = "Check the format and size of " + rejected.join(", ") + ".";
    input.value = "";
    render();
  });

  field.append(labeledControl("Attach to " + cardSides[side], input), message, list);

  return {
    field,
    replace(items = []) {
      for (const item of entries) if (item.url) URL.revokeObjectURL(item.url);
      entries = [...items];
      message.textContent = "";
      render();
    },
    setDisabled(value) {
      disabled = value;
      input.disabled = value;
      list.querySelectorAll("button").forEach(button => { button.disabled = value; });
    },
    async upload(progress) {
      const digests = [];
      for (const item of entries) {
        if (item.file) {
          progress.textContent = "Uploading " + item.file.name + "…";
          const response = await fetch("/api/card-media?kind=" + item.kind, {
            method: "POST",
            headers: { "Content-Type": "application/octet-stream" },
            body: item.file
          });
          if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(error.error || "Could not upload " + item.file.name + ".");
          }
          const { digest } = await response.json();
          if (!digests.includes(digest)) digests.push(digest);
        } else if (!digests.includes(item.digest)) {
          digests.push(item.digest);
        }
      }
      return digests;
    }
  };
}

function cardAttachmentPickers() {
  const front = attachmentPicker("front");
  const back = attachmentPicker("back");
  return {
    front,
    back,
    replace(items = {}) {
      front.replace(items.front);
      back.replace(items.back);
    },
    setDisabled(value) {
      front.setDisabled(value);
      back.setDisabled(value);
    },
    async upload(progress) {
      return { front: await front.upload(progress), back: await back.upload(progress) };
    }
  };
}
