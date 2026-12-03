// Give clear feedback while server-rendered forms wait for the graph.
document.querySelectorAll("form[data-busy-label]").forEach((form) => {
  form.addEventListener("submit", () => {
    const button = form.querySelector("button[type='submit']");
    if (!button) return;
    button.disabled = true;
    button.dataset.originalLabel = button.textContent;
    button.textContent = form.dataset.busyLabel;
  });
});
