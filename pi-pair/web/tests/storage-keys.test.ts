import { STORAGE_KEY_MOVES, migrateStorageKeys } from "../src/core/storage-keys.ts";

function memoryStore(): Storage {
  const memory = new Map<string, string>();
  return {
    get length() {
      return memory.size;
    },
    clear() {
      memory.clear();
    },
    getItem(key: string) {
      return memory.has(key) ? (memory.get(key) ?? null) : null;
    },
    key(index: number) {
      return [...memory.keys()][index] ?? null;
    },
    removeItem(key: string) {
      memory.delete(key);
    },
    setItem(key: string, value: string) {
      memory.set(key, String(value));
    },
  };
}

const samples: readonly (readonly [string, string, string])[] = STORAGE_KEY_MOVES.map(
  ([oldKey, nextKey]) => [oldKey, nextKey, `saved:${oldKey}`],
);

for (const [oldKey, nextKey, value] of samples) {
  const fresh = memoryStore();
  migrateStorageKeys(fresh);
  if (fresh.getItem(nextKey) != null || fresh.getItem(oldKey) != null) {
    throw new Error("empty storage was written for " + nextKey);
  }

  const store = memoryStore();
  store.setItem(oldKey, value);
  migrateStorageKeys(store);
  if (store.getItem(nextKey) !== value) {
    throw new Error("old key was not copied to " + nextKey);
  }
  if (store.getItem(oldKey) !== value) {
    throw new Error("old key was removed: " + oldKey);
  }

  store.setItem(nextKey, "kept");
  store.setItem(oldKey, "stale");
  migrateStorageKeys(store);
  if (store.getItem(nextKey) !== "kept") {
    throw new Error("new key was overwritten: " + nextKey);
  }
}

if (samples.length !== 4) throw new Error("storage key table changed size");
