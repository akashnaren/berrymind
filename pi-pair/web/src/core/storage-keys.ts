/** Browser storage names. Old openpi.* keys are copied once if the new key is empty. */

export const SETTINGS_KEY = "berrymind.settings";
export const TURNS_KEY = "berrymind.transcript";
export const WEB_SEARCH_KEY = "berrymind.webSearch";
export const SPLASH_KEY = "berrymind.splash";

export const STORAGE_KEY_MOVES: readonly (readonly [string, string])[] = [
  ["openpi.settings", SETTINGS_KEY],
  ["openpi.transcript", TURNS_KEY],
  ["openpi.webSearch", WEB_SEARCH_KEY],
  ["openpi.splash", SPLASH_KEY],
];

export function migrateStorageKeys(storage: Storage | null): void {
  if (!storage) return;
  for (const [oldKey, nextKey] of STORAGE_KEY_MOVES) {
    try {
      if (storage.getItem(nextKey) != null) continue;
      const value = storage.getItem(oldKey);
      if (value == null) continue;
      storage.setItem(nextKey, value);
    } catch {
      /* private mode can refuse the write */
    }
  }
}
