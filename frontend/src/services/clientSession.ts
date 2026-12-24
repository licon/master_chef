export const CLIENT_ID_STORAGE_KEY = "master_chef:client_id";
export const CLIENT_ID_HEADER = "X-Client-Id";
const CLIENT_ID_PATTERN = /^[a-zA-Z0-9_-]{8,64}$/;

export interface MinimalStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

let memoryFallbackClientId: string | null = null;

/**
 * Generate an RFC 4122 UUIDv4 with graceful fallbacks for non-HTTPS origins and Node test runners.
 */
export function generateUuidV4(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  if (typeof globalThis.crypto?.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return `mc_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 12)}`;
}

export function isValidClientId(value: string | null | undefined): value is string {
  return typeof value === "string" && CLIENT_ID_PATTERN.test(value.trim());
}

function resolveBrowserLocalStorage(): MinimalStorage | undefined {
  if (typeof window === "undefined") {
    return undefined;
  }
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}

/**
 * Read or initialize a persistent browser-scoped UUID in `localStorage` (falling back to memory).
 */
export function getOrCreateClientId(customStorage?: MinimalStorage | null): string {
  const storage: MinimalStorage | undefined =
    customStorage !== undefined ? (customStorage ?? undefined) : resolveBrowserLocalStorage();

  if (storage) {
    try {
      const existing = storage.getItem(CLIENT_ID_STORAGE_KEY)?.trim();
      if (isValidClientId(existing)) {
        memoryFallbackClientId = existing;
        return existing;
      }
    } catch {
      // Degrade cleanly to in-memory ID if localStorage read throws (e.g. strict privacy mode)
    }
  }

  if (customStorage === undefined && isValidClientId(memoryFallbackClientId)) {
    return memoryFallbackClientId;
  }

  const created = generateUuidV4();
  if (customStorage === undefined) {
    memoryFallbackClientId = created;
  }
  if (storage) {
    try {
      storage.setItem(CLIENT_ID_STORAGE_KEY, created);
    } catch {
      // Ignore quota / strict privacy mode write errors
    }
  }
  return created;
}

export function getClientHeaders(): Record<string, string> {
  return {
    [CLIENT_ID_HEADER]: getOrCreateClientId(),
  };
}

export function resetMemoryClientIdForTest(): void {
  memoryFallbackClientId = null;
}
