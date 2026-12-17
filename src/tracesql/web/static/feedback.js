const trigger = document.querySelector("[data-feedback-open]");
const dialog = document.getElementById("feedback-dialog");
const form = dialog.querySelector("form");
const send = form.querySelector('button[type="submit"]');
const close = dialog.querySelector("[data-feedback-close]");
const success = dialog.querySelector("[data-feedback-success]");
const done = success.querySelector("button");
const status = dialog.querySelector("[data-feedback-status]");
const error = dialog.querySelector("[data-feedback-error]");
const comments = form.elements.comments;

trigger.addEventListener("click", () => dialog.showModal());
for (const button of dialog.querySelectorAll("[data-feedback-close]")) {
  button.addEventListener("click", () => dialog.close());
}
dialog.addEventListener("close", () => {
  trigger.focus({ preventScroll: true });
  if (success.hidden) return;
  success.hidden = true;
  form.hidden = false;
  status.textContent = "";
});
dialog.addEventListener("keydown", event => {
  if (event.key !== "Tab") return;
  const last = success.hidden ? (send.disabled ? close : send) : done;
  const boundary = event.shiftKey ? close : last;
  if (document.activeElement !== boundary) return;
  event.preventDefault();
  (event.shiftKey ? last : close).focus();
});

dialog.querySelector("[data-feedback-clear]").addEventListener("click", () => {
  const rating = form.querySelector("input[name=rating]:checked");
  if (rating) rating.checked = false;
});
comments.addEventListener("input", () => comments.setCustomValidity(""));
form.addEventListener("submit", async event => {
  event.preventDefault();
  if (send.disabled) return;
  error.textContent = "";
  if (!comments.value.trim()) {
    comments.setCustomValidity("Enter a comment.");
    comments.reportValidity();
    return;
  }

  const data = new FormData(form);
  const rating = data.get("rating");
  const payload = {
    page: form.dataset.page,
    rating: rating === null ? null : Number(rating),
    category: data.get("category"),
    comments: data.get("comments"),
    email: data.get("email") || null,
  };
  if (form.contains(document.activeElement)) close.focus();
  send.disabled = true;
  form.inert = true;
  status.textContent = "Sending feedback…";
  try {
    const response = await fetch(form.dataset.endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      mode: "same-origin",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(15000),
    });
    const result = await response.json();
    if (!response.ok) {
      status.textContent = "";
      error.textContent = result.message || "Feedback could not be sent. Try again.";
      return;
    }
    form.reset();
    form.hidden = true;
    success.hidden = false;
    status.textContent = result.message;
    if (dialog.open) done.focus();
  } catch {
    status.textContent = "";
    error.textContent = "Feedback could not be sent. Try again.";
  } finally {
    form.inert = false;
    send.disabled = false;
  }
});
