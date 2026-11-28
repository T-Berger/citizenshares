const formats = document.getElementById("card-formats");
const preview = document.getElementById("card-preview");
const download = document.getElementById("download-card");
const status = document.getElementById("copy-status");

function updateCard() {
  const selected = formats.querySelector("input:checked");
  preview.src = selected.dataset.url;
  download.href = selected.dataset.url;
  download.download = `citizenshares-idea-${formats.dataset.idea}-${selected.value}.png`;
  document.getElementById("download-label").textContent = `Download ${selected.value} PNG`;
}

function enableCopy(buttonId, fieldId, label) {
  const button = document.getElementById(buttonId);
  const field = document.getElementById(fieldId);
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = `${label} copied.`;
    } catch {
      field.focus();
      field.select();
      status.textContent = `${label} selected. Use your device’s Copy command.`;
    }
  });
  button.hidden = false;
}

formats.addEventListener("change", updateCard);
formats.hidden = false;
window.addEventListener("pageshow", updateCard);
enableCopy("copy-link", "idea-link", "Link");
enableCopy("copy-caption", "share-caption", "Caption");
