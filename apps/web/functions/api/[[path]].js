// Cloudflare Pages Function — proxies /api/* to the Fly.io backend.
// This runs on Cloudflare's edge, so the browser never hits the backend directly.

const BACKEND = 'https://wordis-backend.fly.dev'

export async function onRequest(context) {
  const { request, params } = context

  // params.path for [[path]].js can be a string or array of segments.
  // Normalize to a string like "auth/google/config".
  let path = params.path || ''
  if (Array.isArray(path)) {
    path = path.join('/')
  }

  const url = new URL(request.url)
  const backendUrl = `${BACKEND}/${path}${url.search}`

  // Handle CORS preflight
  if (request.method === 'OPTIONS') {
    return new Response(null, {
      status: 204,
      headers: {
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, PATCH, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization',
        'Access-Control-Max-Age': '86400',
      },
    })
  }

  // Build the proxied request, forwarding method, headers, and body.
  const headers = new Headers(request.headers)
  headers.delete('host')

  const init = {
    method: request.method,
    headers,
    redirect: 'manual',
  }

  // Forward body for POST/PUT/PATCH
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    init.body = request.body
  }

  try {
    const resp = await fetch(backendUrl, init)

    // Return the response with CORS headers
    const newHeaders = new Headers(resp.headers)
    newHeaders.set('Access-Control-Allow-Origin', '*')

    return new Response(resp.body, {
      status: resp.status,
      statusText: resp.statusText,
      headers: newHeaders,
    })
  } catch (err) {
    return new Response(JSON.stringify({ detail: `Backend error: ${err.message}` }), {
      status: 502,
      headers: {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
      },
    })
  }
}
