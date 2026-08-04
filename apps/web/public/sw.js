// Self-destructing service worker — unregisters itself immediately.
// This replaces the old caching SW that was serving stale JS.
self.addEventListener('install', () => {
  self.skipWaiting()
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      // Delete all caches
      const keys = await caches.keys()
      await Promise.all(keys.map((k) => caches.delete(k)))
      // Unregister all service workers
      const registrations = await self.registration.unregister()
      // Take control of all clients
      await self.clients.claim()
    })(),
  )
})

// Pass through all requests — no caching.
self.addEventListener('fetch', (event) => {
  event.respondWith(fetch(event.request))
})
