// OAuth callback page — served as a Pages Function at /callback
//
// In the server-side OAuth flow, Google redirects to the backend
// (jarword.fly.dev/auth/google/callback), which exchanges the code and
// then redirects the browser here with ?status=success&email=xxx or
// ?error=xxx. This page postMessages the result to the parent window.
export async function onRequestGet({ request }) {
  const url = new URL(request.url)
  const status = url.searchParams.get('status')
  const email = url.searchParams.get('email')
  const error = url.searchParams.get('error')
  const code = url.searchParams.get('code')

  const html = `<!DOCTYPE html>
<html>
<head>
  <title>Google Auth Callback</title>
  <meta charset="utf-8" />
  <style>
    body { font-family: -apple-system, sans-serif; text-align: center; padding: 40px; }
    .status { font-size: 18px; color: #666; }
    .success { color: #22c55e; }
    .error { color: #ef4444; }
  </style>
</head>
<body>
  <p class="status" id="msg">Completing authentication...</p>
  <script>
    (function () {
      var msg = document.getElementById('msg');
      try {
        var data = { type: 'google-auth-callback' };
        var status = ${JSON.stringify(status)};
        var email = ${JSON.stringify(email)};
        var error = ${JSON.stringify(error)};
        var code = ${JSON.stringify(code)};

        if (error) {
          data.error = error;
          msg.textContent = 'Authentication failed: ' + error;
          msg.className = 'status error';
        } else if (status === 'success') {
          data.status = 'success';
          data.email = email;
          msg.textContent = 'Authentication successful! Closing...';
          msg.className = 'status success';
        } else if (code) {
          // Fallback: if we got a code directly (old flow), pass it back.
          data.code = code;
          msg.textContent = 'Authentication successful! Closing...';
          msg.className = 'status success';
        } else {
          data.error = 'No status or code returned';
          msg.textContent = 'Error: No auth result returned';
          msg.className = 'status error';
        }

        if (window.opener && !window.opener.closed) {
          window.opener.postMessage(data, window.location.origin);
        } else {
          // No opener — redirect the main window instead.
          msg.textContent = 'Authenticated. Redirecting...';
          window.location.href = '/';
        }
        setTimeout(function () { window.close(); }, 1000);
      } catch (e) {
        msg.textContent = 'Error: ' + e.message;
        msg.className = 'status error';
      }
    })();
  </script>
</body>
</html>`;
  return new Response(html, {
    headers: { 'Content-Type': 'text/html; charset=utf-8' },
  });
}
