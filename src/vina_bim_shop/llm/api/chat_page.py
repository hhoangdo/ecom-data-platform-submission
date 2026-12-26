"""The analyst chat page. Python source, so every image that has the service also has the page."""

import base64
import hashlib

_STYLE = """
:root { color-scheme: light dark; font: 16px/1.5 system-ui, sans-serif; }
body { max-width: 46rem; margin: 2rem auto; padding: 0 1rem; }
textarea { width: 100%; box-sizing: border-box; font: inherit; padding: .5rem; }
button { font: inherit; padding: .4rem 1rem; margin-top: .5rem; }
#answer { white-space: pre-wrap; overflow-wrap: anywhere; }
dt { font-weight: 600; margin-top: .75rem; }
dd { margin: 0; overflow-wrap: anywhere; }
"""

_SCRIPT = """
const session = crypto.randomUUID();
const at = (id) => document.getElementById(id);
const messages = {
  401: "Your login was not accepted. Reload the page and sign in again.",
  422: "The question was not accepted. Use between 1 and 4,000 characters.",
  429: "Too many questions at once. Wait a few seconds, then ask again.",
};
function describe(citation) {
  if (citation.kind === "drift")
    return `Drift result for ${citation.monitoring_date}, compared with ${citation.baseline_date} (${citation.result_sha256.slice(0, 12)})`;
  return `${citation.source_path || citation.document_id}, version ${citation.version} (${citation.content_sha256.slice(0, 12)})`;
}
at("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = at("message").value.trim();
  if (!message) return;
  const started = Date.now();
  const tick = () => { at("status").textContent = `Checking the evidence. ${Math.round((Date.now() - started) / 1000)} s`; };
  at("send").disabled = true;
  at("result").hidden = true;
  tick();
  const timer = setInterval(tick, 1000);
  let status = "";
  try {
    const reply = await fetch("/v1/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: session, message }),
    });
    const body = reply.ok ? await reply.json() : null;
    at("answer").textContent = body ? body.answer : messages[reply.status] || `The assistant is unavailable (HTTP ${reply.status}).`;
    at("safety").textContent = body ? body.safety_action : "Not reported";
    at("request-id").textContent = reply.headers.get("X-Request-ID") || "Not reported";
    const citations = body ? body.claims.flatMap((claim) => claim.citations).map(describe) : [];
    at("citations").replaceChildren(...(citations.length ? citations : ["None"]).map((text) => {
      const item = document.createElement("li");
      item.textContent = text;
      return item;
    }));
    at("result").hidden = false;
  } catch {
    status = "The assistant could not be reached. Check your connection, then ask again.";
  } finally {
    clearInterval(timer);
    at("status").textContent = status;
    at("send").disabled = false;
  }
});
"""


def _source(text: str) -> str:
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


CONTENT_SECURITY_POLICY = (
    f"default-src 'none'; style-src {_source(_STYLE)}; script-src {_source(_SCRIPT)}; "
    "connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)

CHAT_PAGE = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vina Bim Shop data assistant</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
<h1>Vina Bim Shop data assistant</h1>
<p>Ask about metric definitions, runbooks, or a change in customer order frequency.</p>
<form id="form">
<label for="message">Your question</label>
<textarea id="message" rows="3" maxlength="4000" required></textarea>
<button id="send">Ask</button>
</form>
<p id="status" role="status"></p>
<section id="result" aria-live="polite" hidden>
<h2>Answer</h2>
<div id="answer"></div>
<dl>
<dt>Citations</dt><dd><ul id="citations"></ul></dd>
<dt>Safety result</dt><dd id="safety"></dd>
<dt>Request ID</dt><dd id="request-id"></dd>
</dl>
</section>
</main>
<script>{_SCRIPT}</script>
</body>
</html>
"""

__all__ = ["CHAT_PAGE", "CONTENT_SECURITY_POLICY"]
