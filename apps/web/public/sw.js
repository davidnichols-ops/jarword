/* Jarword service worker — offline support.
 *
 * Strategies:
 *  - App shell (HTML, JS, CSS, fonts): cache-first with network fallback.
 *  - API requests (/api/*): network-first with cache fallback.
 *  - Navigations: network-first falling back to the cached shell.
 *
 * On activate, old caches (any whose name doesn't match the current
 * CACHE_VERSION) are deleted.
 */

const CACHE_VERSION = 'jarword-v1'
const SHELL_CACHE = `${CACHE_VERSION}-shell`
const API_CACHE = `${CACHE_VERSION}-api`

/** App-shell assets pre-cached on install. The HTML and main entry are
 *  cached so the app can boot offline; hashed JS/CSS chunks are picked up
 *  on the fly via the fetch handler. */
const SHELL_ASSETS = [
  '/',
  '/index.html',
  '/favicon.ico',
]

// ─── Install: pre-cache the app shell ──────────────────────────────────────
self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SHELL_CACHE)
      // addAll fails atomically if any request fails; cache individually
      // so a missing optional asset (e.g. favicon) doesn't break install.
      await Promise.all(
        SHELL_ASSETS.map((url) =>
          cache.add(new Request(url, { cache: 'reload' })).catch(() => {}),
        ),
      )
      await self.skipWaiting()
    })(),
  )
})

// ─── Activate: clean up old caches ─────────────────────────────────────────
self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys()
      await Promise.all(
        keys
          .filter((key) => !key.startsWith(CACHE_VERSION))
          .map((key) => caches.delete(key)),
      )
      await self.clients.claim()
    })(),
  )
})

// ─── Fetch: route requests to the right strategy ───────────────────────────
self.addEventListener('fetch', (event) => {
  const { request } = event

  // Only handle GET; let the browser handle everything else.
  if (request.method !== 'GET') return

  const url = new URL(request.url)

  // Ignore cross-origin requests (e.g. analytics, CDN fonts).
  if (url.origin !== self.location.origin) return

  // API requests → network-first with cache fallback.
  if (url.pathname.startsWith('/api/')) {
    event.respondWith(networkFirst(request, API_CACHE))
    return
  }

  // Navigations → network-first, fall back to cached shell.
  if (request.mode === 'navigate') {
    event.respondWith(networkFirst(request, SHELL_CACHE, '/index.html'))
    return
  }

  // Static assets (JS, CSS, fonts, images) → cache-first.
  event.respondWith(cacheFirst(request, SHELL_CACHE))
})

// ─── Strategies ─────────────────────────────────────────────────────────────

/** Cache-first: serve from cache if present, otherwise fetch and cache. */
async function cacheFirst(request, cacheName) {
  const cache = await caches.open(cacheName)
  const cached = await cache.match(request)
  if (cached) return cached
  try {
    const response = await fetch(request)
    if (response.ok) cache.put(request, response.clone())
    return response
  } catch (err) {
    // No cache and no network — return a minimal fallback for fonts/images.
    return Response.error()
  }
}

/** Network-first: try the network, fall back to cache when offline. */
async function networkFirst(request, cacheName, fallbackUrl) {
  const cache = await caches.open(cacheName)
  try {
    const response = await fetch(request)
    if (response.ok) cache.put(request, response.clone())
    return response
  } catch (err) {
    const cached = await cache.match(request)
    if (cached) return cached
    if (fallbackUrl) {
      const fallback = await cache.match(fallbackUrl)
      if (fallback) return fallback
    }
    return Response.error()
  }
}

// ─── Message API: "Download for offline" ────────────────────────────────────
//
// The app posts a list of document/API URLs to cache via:
//   navigator.serviceWorker.controller.postMessage({ type: 'CACHE_URLS', urls: [...] })
self.addEventListener('message', (event) => {
  const data = event.data
  if (data && data.type === 'CACHE_URLS' && Array.isArray(data.urls)) {
    event.waitUntil(
      (async () => {
        const cache = await caches.open(API_CACHE)
        await Promise.all(
          data.urls.map((url) =>
            cache
              .add(new Request(url, { cache: 'reload' }))
              .catch(() => {}),
          ),
        )
        // Notify the client that caching finished.
        const client = event.source
        if (client) {
          client.postMessage({ type: 'CACHE_URLS_DONE', ok: true })
        }
      })(),
    )
  }
})
