/**
 * GPU resources (materials, textures, geometries) shared by many builds, so the chunks of an
 * endless map draw with one material per key instead of one per chunk. A builder given a
 * `SharedResources` takes its materials from it and leaves them alone on its own `dispose`; the
 * owner of the cache frees them all at once. A builder given none makes its own, as for a static
 * map, and frees them with itself.
 */

/**
 * @template T
 * @typedef {object} SharedEntry
 * @property {T} value Resource.
 * @property {(value: T) => void} free Frees it.
 */

/**
 * Frees a resource with a `dispose` method; null is skipped.
 * @param {{dispose: () => void} | null | undefined} value Resource.
 */
export function disposeResource(value) {
  value?.dispose();
}

export class SharedResources {
  constructor() {
    /** @type {Map<string, SharedEntry<unknown>>} */
    this.entries = new Map();
  }

  /**
   * The resource under a key, made on first use.
   * @template T
   * @param {string} key Key.
   * @param {() => T} make Maker, called once per key.
   * @param {(value: T) => void} [free] Frees it; `dispose()` by default.
   * @returns {T} Resource.
   */
  get(key, make, free = /** @type {(value: T) => void} */ (disposeResource)) {
    let entry = this.entries.get(key);
    if (!entry) {
      entry = /** @type {SharedEntry<unknown>} */ ({ value: make(), free });
      this.entries.set(key, entry);
    }
    return /** @type {T} */ (entry.value);
  }

  /** @returns {number} Resources held. */
  get size() {
    return this.entries.size;
  }

  /** Frees every resource. */
  dispose() {
    for (const entry of this.entries.values()) entry.free(entry.value);
    this.entries.clear();
  }
}

/**
 * Resource getter for one build: from the shared cache when there is one, otherwise from a cache of
 * the build's own (still one resource per key within the build), whose free is recorded in `owned`
 * so the build frees it itself.
 * @param {SharedResources | undefined} shared Shared cache.
 * @param {(() => void)[]} owned Frees of the build's own resources.
 * @returns {<T>(key: string, make: () => T, free?: (value: T) => void) => T} Getter.
 */
export function resourceGetter(shared, owned) {
  let cache = shared;
  if (!cache) {
    const own = new SharedResources();
    owned.push(() => own.dispose());
    cache = own;
  }
  const from = cache;
  return (key, make, free = /** @type {(value: unknown) => void} */ (disposeResource)) => from.get(key, make, free);
}
