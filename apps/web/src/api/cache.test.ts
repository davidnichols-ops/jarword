/** Tests for API cache — TTL caching and request deduplication. */

import { describe, it, expect, beforeEach, vi } from 'vitest'
import { apiCache, TTLS, getTTL } from './cache'

describe('ApiCache', () => {
  beforeEach(() => {
    apiCache.clear()
  })

  it('caches a response and returns it on second call', async () => {
    const fetcher = vi.fn().mockResolvedValue({ data: 'hello' })
    const r1 = await apiCache.fetch('key1', fetcher)
    const r2 = await apiCache.fetch('key1', fetcher)
    expect(r1).toEqual({ data: 'hello' })
    expect(r2).toEqual({ data: 'hello' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('deduplicates concurrent requests for the same key', async () => {
    const fetcher = vi.fn().mockImplementation(
      () => new Promise((resolve) => setTimeout(() => resolve('result'), 50)),
    )
    const [r1, r2, r3] = await Promise.all([
      apiCache.fetch('dup-key', fetcher),
      apiCache.fetch('dup-key', fetcher),
      apiCache.fetch('dup-key', fetcher),
    ])
    expect(r1).toBe('result')
    expect(r2).toBe('result')
    expect(r3).toBe('result')
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('expires cached data after TTL', async () => {
    vi.useFakeTimers()
    const fetcher = vi.fn().mockResolvedValue('fresh')
    await apiCache.fetch('expire-key', fetcher)
    expect(fetcher).toHaveBeenCalledTimes(1)
    // Advance past the default TTL (1 minute)
    vi.advanceTimersByTime(61 * 1000)
    await apiCache.fetch('expire-key', fetcher)
    expect(fetcher).toHaveBeenCalledTimes(2)
    vi.useRealTimers()
  })

  it('invalidate removes a specific key', async () => {
    const fetcher = vi.fn().mockResolvedValue('data')
    await apiCache.fetch('invalidate-me', fetcher)
    apiCache.invalidate('invalidate-me')
    await apiCache.fetch('invalidate-me', fetcher)
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('invalidatePrefix removes all matching keys', async () => {
    const fetcher1 = vi.fn().mockResolvedValue('a')
    const fetcher2 = vi.fn().mockResolvedValue('b')
    await apiCache.fetch('GET:/projects/p1/docs', fetcher1)
    await apiCache.fetch('GET:/projects/p1/graphs', fetcher2)
    apiCache.invalidatePrefix('GET:/projects/p1')
    await apiCache.fetch('GET:/projects/p1/docs', fetcher1)
    await apiCache.fetch('GET:/projects/p1/graphs', fetcher2)
    expect(fetcher1).toHaveBeenCalledTimes(2)
    expect(fetcher2).toHaveBeenCalledTimes(2)
  })

  it('clear removes all entries', async () => {
    const fetcher = vi.fn().mockResolvedValue('x')
    await apiCache.fetch('key-a', fetcher)
    await apiCache.fetch('key-b', fetcher)
    apiCache.clear()
    const stats = apiCache.getStats()
    expect(stats.size).toBe(0)
  })

  it('tracks hit and miss statistics', async () => {
    const fetcher = vi.fn().mockResolvedValue('tracked')
    await apiCache.fetch('stat-key', fetcher) // miss
    await apiCache.fetch('stat-key', fetcher) // hit
    const stats = apiCache.getStats()
    expect(stats.requests).toBe(2)
    expect(stats.hits).toBe(1)
    expect(stats.misses).toBe(1)
    expect(stats.hitRate).toBe(0.5)
  })

  it('does not cache rejected promises', async () => {
    let callCount = 0
    const fetcher = vi.fn().mockImplementation(() => {
      callCount++
      if (callCount === 1) return Promise.reject(new Error('fail'))
      return Promise.resolve('success')
    })
    await expect(apiCache.fetch('error-key', fetcher)).rejects.toThrow('fail')
    await expect(apiCache.fetch('error-key', fetcher)).resolves.toBe('success')
    expect(fetcher).toHaveBeenCalledTimes(2)
  })

  it('handles different types correctly', async () => {
    await apiCache.fetch('num-key', () => Promise.resolve(42))
    await apiCache.fetch('str-key', () => Promise.resolve('hello'))
    await apiCache.fetch('obj-key', () => Promise.resolve({ a: 1, b: [2, 3] }))
    const n = await apiCache.fetch('num-key', () => Promise.resolve(99))
    const s = await apiCache.fetch('str-key', () => Promise.resolve('world'))
    const o = await apiCache.fetch('obj-key', () => Promise.resolve({ a: 0 }))
    expect(n).toBe(42)
    expect(s).toBe('hello')
    expect(o).toEqual({ a: 1, b: [2, 3] })
  })
})

describe('TTL configuration', () => {
  it('projects TTL is 5 minutes', () => {
    expect(TTLS.projects).toBe(5 * 60 * 1000)
  })

  it('documents TTL is 2 minutes', () => {
    expect(TTLS.documents).toBe(2 * 60 * 1000)
  })

  it('graphs TTL is 1 minute', () => {
    expect(TTLS.graphs).toBe(60 * 1000)
  })

  it('nodes TTL is 30 seconds', () => {
    expect(TTLS.nodes).toBe(30 * 1000)
  })

  it('getTTL returns projects TTL for /projects path', () => {
    expect(getTTL('GET:/projects')).toBe(TTLS.projects)
  })

  it('getTTL returns documents TTL for /documents path', () => {
    expect(getTTL('GET:/projects/p1/documents')).toBe(TTLS.documents)
  })

  it('getTTL returns graphs TTL for /graphs path', () => {
    expect(getTTL('GET:/projects/p1/graphs/head')).toBe(TTLS.graphs)
  })

  it('getTTL returns nodes TTL for /nodes path', () => {
    expect(getTTL('GET:/projects/p1/graphs/g1/nodes/n1')).toBe(TTLS.nodes)
  })

  it('getTTL returns default TTL for unknown paths', () => {
    expect(getTTL('GET:/events')).toBe(TTLS.default)
  })
})
