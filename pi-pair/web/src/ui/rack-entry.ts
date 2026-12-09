const RACK_URL = "/static/rack.js";
const LOAD_FAILED = "The rack view could not be loaded.";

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
  let loading: Promise<RackModule> | null = null;
  const load = (): Promise<RackModule> => {
    if (!loading) {
      loading = import(RACK_URL)
        .then((mod: unknown) => {
          if (!isRackModule(mod)) throw new Error(LOAD_FAILED);
          return mod;
        })
        .catch((error: unknown) => {
          loading = null;
          throw error;
        });
    }
    return loading;
  };
  const warm = (): void => {
    load().catch(() => {});
  };
  button.addEventListener("pointerenter", warm, { once: true });
  button.addEventListener("focus", warm, { once: true });
  button.addEventListener("touchstart", warm, { once: true, passive: true });
  button.addEventListener("click", () => {
    load()
      .then((mod) => mod.toggleRack())
      .catch(() => {
        button.title = LOAD_FAILED;
      });
  });
}
