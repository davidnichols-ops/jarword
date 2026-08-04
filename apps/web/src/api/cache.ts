/** API cache — lightweight in-memory cache with TTL and request deduplication.
 *
 * Wraps the existing `api` client to add:
 * - Response caching with per-key TTL (5min projects, 1min graphs, 30s nodes)
 * - In-flight request deduplication (same key only fetches once)
 * - Manual invalidation by key prefix
 * - Cache stats (size, hit/miss count) for the settings page
 *
 * This is intentionally lightweight (no external dependency) to avoid
 * refactoring every component that uses the store. The store continues
 * to call `api.*` methods; the cache layer intercepts at the fetch level.
 */

/** Cache entry with expiry timestamp. */
interface CacheEntry<T> {
  data: T
  expiresAt: number
}

/** In-flight request promise for deduplication. */
interface InFlightEntry<T> {
  promise: Promise<T>
}

/** Default TTLs by key category (ms). */
const TTLS = {
  projects: 5 * 60 * 1000,   // 5 minutes
  documents: 2 * 60 * 1000,  // 2 minutes
  graphs: 60 * 1000,          // 1 minute
  nodes: 30 * 1000,           // 30 seconds
  default: 60 * 1000,         // 1 minute
} as const

/** Determine the TTL for a cache key based on its path. */
function getTTL(key: string): number {
  if (key.includes('/projects') && !key.includes('/documents') && !key.includes('/graphs')) {
    return TTLS.projects
  }
  if (key.includes('/documents')) return TTLS.documents
  if (key.includes('/nodes')) return TTLS.nodes
  if (key.includes('/graphs')) return TTLS.graphs
  return TTLS.default
}

class ApiCache {
  private cache = new Map<string, CacheEntry<unknown>>()
  private inFlight = new Map<string, InFlightEntry<unknown>>()
  private stats = {
    hits: 0,
    misses: 0,
    requests: 0,
  }

  /** Get cached data if valid, otherwise undefined. */
  private getCached<T>(key: string): T | undefined {
    const entry = this.cache.get(key) as CacheEntry<T> | undefined
    if (!entry) return undefined
    if (Date.now() > entry.expiresAt) {
      this.cache.delete(key)
      return undefined
    }
    return entry.data
  }

  /** Store data in cache with TTL. */
  private setCached<T>(key: string, data: T): void {
    this.cache.set(key, {
      data,
      expiresAt: Date.now() + getTTL(key),
    })
  }

  /**
   * Fetch with caching and deduplication.
   * If cached data exists and is fresh, returns it immediately.
   * If a request for this key is already in-flight, waits for it.
   * Otherwise, calls the fetcher and caches the result.
   */
  async fetch<T>(key: string, fetcher: () => Promise<T>): Promise<T> {
    this.stats.requests++

    // Check cache
    const cached = this.getCached<T>(key)
    if (cached !== undefined) {
      this.stats.hits++
      return cached
    }

    // Check in-flight
    const existing = this.inFlight.get(key) as InFlightEntry<T> | undefined
    if (existing) {
      return existing.promise
    }

    // Make the request
    this.stats.misses++
    const promise = fetcher().then((data) => {
      this.setCached(key, data)
      this.inFlight.delete(key)
      return data
    }).catch((err) => {
      this.inFlight.delete(key)
      throw err
    })

    this.inFlight.set(key, { promise })
    return promise
  }

  /** Invalidate a single cache key. */
  invalidate(key: string): void {
    this.cache.delete(key)
    this.inFlight.delete(key)
  }

  /** Invalidate all cache keys matching a prefix. */
  invalidatePrefix(prefix: string): void {
    for (const key of [...this.cache.keys()]) {
      if (key.startsWith(prefix)) this.cache.delete(key)
    }
    for (const key of [...this.inFlight.keys()]) {
      if (key.startsWith(prefix)) this.inFlight.delete(key)
    }
  }

  /** Clear the entire cache and reset stats. */
  clear(): void {
    this.cache.clear()
    this.inFlight.clear()
    this.stats = { hits: 0, misses: 0, requests: 0 }
  }

  /** Get cache stats. */
  getStats(): { size: number; hits: number; misses: number; requests: number; hitRate: number } {
    return {
      size: this.cache.size,
      hits: this.stats.hits,
      misses: this.stats.misses,
      requests: this.stats.requests,
      hitRate: this.stats.requests > 0 ? this.stats.hits / this.stats.requests : 0,
    }
  }

  /** Get the TTL for a key (for testing). */
  getTTL(key: string): number {
    return getTTL(key)
  }
}

/** Singleton cache instance. */
export const apiCache = new ApiCache()

/** Exported for testing. */
export { TTLS, getTTL }
