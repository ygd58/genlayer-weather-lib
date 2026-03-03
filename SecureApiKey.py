# { "Depends": "py-genlayer:test" }
# SecureApiKey.py - GenLayer Intelligent Contract
# Off-chain API key manager using the real GenLayer API.
#
# Security model:
#   - API keys are NEVER stored on-chain
#   - Keys are fetched ephemerally inside each validator's sandbox
#   - Only the ACL (allowed addresses) is stored on-chain
#   - Resolver URLs are public metadata; only the VALUES are private

import json
from genlayer import *


class SecureApiKeyManager(gl.Contract):
    """
    Utility contract for managing off-chain API secrets.

    Pattern
    -------
    1. Owner registers a named secret with a resolver URL
    2. Whitelisted contracts call get_secret(name) to fetch the value
    3. The value is fetched inside validator sandbox via gl.nondet.web.get_webpage
    4. Value is used ephemerally — never written to storage

    Supported resolver response shapes
    -----------------------------------
    {"value": "<secret>"}                       — generic wrapper
    {"data": {"data": {"value": "<secret>"}}}   — HashiCorp Vault KV v2
    {"SecretString": "<secret>"}                — AWS Secrets Manager
    "<secret>"                                  — raw plaintext
    """

    owner: str
    secret_registry: TreeMap[str, str]  # name -> resolver URL
    acl: TreeMap[str, str]              # name -> comma-separated allowed addresses

    def __init__(self) -> None:
        self.owner = gl.message.sender_address
        self.secret_registry = TreeMap()
        self.acl = TreeMap()

    # ------------------------------------------------------------------ #
    # Admin  (owner only)                                                 #
    # ------------------------------------------------------------------ #

    @gl.public.write
    def register_secret(
        self, name: str, resolver_url: str, allowed_callers: str = ""
    ) -> None:
        """
        Register a named secret resolver.

        Parameters
        ----------
        name             : Logical name e.g. "openweathermap_key"
        resolver_url     : HTTPS URL returning the secret value.
                           Examples:
                             https://vault.example.com/v1/secret/data/owm
                             https://secrets.myapp.com/get?name=owm_key
        allowed_callers  : Comma-separated addresses allowed to read.
                           Empty string = owner only.
        """
        assert gl.message.sender_address == self.owner, "Only owner"
        assert name, "name required"
        assert resolver_url.startswith("https://"), "HTTPS required"
        self.secret_registry[name] = resolver_url
        self.acl[name] = allowed_callers

    @gl.public.write
    def revoke_secret(self, name: str) -> None:
        """Remove a registered secret."""
        assert gl.message.sender_address == self.owner, "Only owner"
        if name in self.secret_registry:
            del self.secret_registry[name]
        if name in self.acl:
            del self.acl[name]

    @gl.public.write
    def update_acl(self, name: str, allowed_callers: str) -> None:
        """Update the access control list for a secret."""
        assert gl.message.sender_address == self.owner, "Only owner"
        assert name in self.secret_registry, "Unknown secret"
        self.acl[name] = allowed_callers

    # ------------------------------------------------------------------ #
    # Read  (ACL-gated, value fetched inside validator sandbox)           #
    # ------------------------------------------------------------------ #

    @gl.public.write
    def get_secret(self, name: str) -> str:
        """
        Fetch and return the value of a named secret.

        Runs inside gl.eq_principle.strict_eq so every validator
        independently resolves the same value before finalising.
        The returned value is NOT written to contract storage.
        """
        self._assert_acl(name)
        url = self.secret_registry.get(name, "")
        assert url, f"Secret '{name}' not registered"

        return gl.eq_principle.strict_eq(
            lambda: _resolve_secret(url)
        )

    @gl.public.view
    def list_secret_names(self) -> str:
        """Return JSON array of registered secret names (not values)."""
        return json.dumps(sorted(self.secret_registry.keys()))

    @gl.public.view
    def get_resolver_url(self, name: str) -> str:
        """Return resolver URL for a secret (owner only)."""
        assert gl.message.sender_address == self.owner, "Only owner"
        return self.secret_registry.get(name, "")

    @gl.public.view
    def get_owner(self) -> str:
        return self.owner

    # ------------------------------------------------------------------ #
    # Internal                                                            #
    # ------------------------------------------------------------------ #

    def _assert_acl(self, name: str) -> None:
        allowed_str = self.acl.get(name, "")
        if not allowed_str:
            assert gl.message.sender_address == self.owner, "ACL denied"
            return
        allowed = [a.strip() for a in allowed_str.split(",")]
        assert (
            gl.message.sender_address in allowed
            or gl.message.sender_address == self.owner
        ), "ACL denied"


# ======================================================================
# Off-chain resolver  (runs inside validator sandbox)
# ======================================================================

def _resolve_secret(url: str) -> str:
    """
    Fetch secret value from resolver URL.
    Handles four common response shapes automatically.
    """
    raw = gl.nondet.web.get_webpage(url, mode="text").strip()

    try:
        obj = json.loads(raw)
    except Exception:
        return raw  # raw plaintext

    # Generic wrapper
    if "value" in obj:
        return str(obj["value"])

    # HashiCorp Vault KV v2
    try:
        return str(obj["data"]["data"]["value"])
    except (KeyError, TypeError):
        pass

    # AWS Secrets Manager
    if "SecretString" in obj:
        secret_str = obj["SecretString"]
        try:
            inner = json.loads(secret_str)
            if isinstance(inner, dict):
                return str(next(iter(inner.values())))
            return str(inner)
        except Exception:
            return secret_str

    raise ValueError(f"Cannot parse secret from: {raw[:200]}")


# ======================================================================
# Local dev proxy  (run this locally + expose via ngrok for testing)
# ======================================================================
#
#   export OWM_API_KEY=your_key
#   export WAPI_KEY=your_key
#
#   python3 -c "
#   import http.server, json, os
#   class H(http.server.BaseHTTPRequestHandler):
#       def do_GET(self):
#           name = self.path.lstrip('/')
#           body = json.dumps({'value': os.environ.get(name,'')}).encode()
#           self.send_response(200)
#           self.send_header('Content-Type','application/json')
#           self.end_headers()
#           self.wfile.write(body)
#       def log_message(self, *a): pass
#   http.server.HTTPServer(('127.0.0.1',8765),H).serve_forever()
#   "
#
#   ngrok http 8765
#
#   # Then register:
#   manager.register_secret(
#       'owm_key',
#       'https://<ngrok-url>/OWM_API_KEY',
#       allowed_callers='<WeatherOracle address>'
#   )
```

---

