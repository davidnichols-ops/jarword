// OAuth callback page — served as a Pages Function at /callback
// Google redirects here with ?code=... and we postMessage it to the parent window.
export async function onRequestGet() {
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
        var params = new URLSearchParams(window.location.search);
        var code = params.get('code');
        var error = params.get('error');
        var data = { type: 'google-auth-callback' };
        if (error) {
          data.error = error;
          msg.textContent = 'Authentication failed: ' + error;
          msg.className = 'status error';
        } else if (code) {
          data.code = code;
          msg.textContent = 'Authentication successful! Closing...';
          msg.className = 'status success';
        } else {
          data.error = 'No code returned from Google';
          msg.textContent = 'Error: No auth code returned';
          msg.className = 'status error';
        }
        if (window.opener && !window.opener.closed) {
          window.opener.postMessage(data, window.location.origin);
        } else {
          msg.textContent = 'Authenticated, but parent window was lost. You can close this tab.';
        }
        setTimeout(function () { window.close(); }, 500);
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
