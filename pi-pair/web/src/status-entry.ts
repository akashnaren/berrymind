import { closeStatus, isStatusOpen, toggleStatus } from "./ui/status";

document.getElementById("statusLink")?.addEventListener("click", () => toggleStatus());
document.getElementById("statusClose")?.addEventListener("click", () => closeStatus());
document.getElementById("statusLayer")?.addEventListener("click", (event) => {
  if (event.target === event.currentTarget) closeStatus();
});
document.addEventListener(
  "keydown",
  (event) => {
    if (event.key !== "Escape" || !isStatusOpen()) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    closeStatus();
  },
  true,
);
