const RACK_URL = "/static/rack.js";

type RackModule = {
  toggleRack: () => void;
};

function isRackModule(value: unknown): value is RackModule {
  if (typeof value !== "object" || value === null || !("toggleRack" in value)) return false;
  return typeof value.toggleRack === "function";
}

export function bindRackEntry(): void {
  const button = document.getElementById("rackLink");
  if (!button || button.tagName !== "BUTTON") return;
  let busy = false;
  button.addEventListener("click", () => {
    if (busy) return;
    busy = true;
    void import(RACK_URL)
      .then((mod: unknown) => {
        if (!isRackModule(mod)) {
          button.title = "The rack view could not be loaded.";
          return;
        }
        mod.toggleRack();
      })
      .catch(() => {
        button.title = "The rack view could not be loaded.";
      })
      .finally(() => {
        busy = false;
      });
  });
}
