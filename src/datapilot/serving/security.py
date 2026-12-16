"""Response hardening and per-visitor rate-limit keys.

The Content-Security-Policy is built once here and reused by the Pages package
(``scripts/package_release.py``) so the Space and the static site send the same
policy. Rate-limit keys are salted hashes of the client address as seen by the
nearest trusted proxy; the address itself is never logged or exported.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections.abc import Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # Imported lazily so the Pages packager can load this file without dependencies.
    from starlette.requests import Request

# Third-party origins the browser may contact, each for a named feature.
SEMANTIC_SEARCH_SCRIPT = "https://cdn.jsdelivr.net"  # transformers.js for in-browser E5 search
SEMANTIC_SEARCH_MODELS = ("https://huggingface.co", "https://*.huggingface.co", "https://*.hf.co")
STATUS_ORIGIN = "https://raw.githubusercontent.com"  # uptime history on the repository's status branch
EMBEDDERS = ("'self'", "https://huggingface.co", "https://*.hf.space")


def content_security_policy(extra_connect: Iterable[str] = ()) -> str:
    connect = ["'self'", SEMANTIC_SEARCH_SCRIPT, *SEMANTIC_SEARCH_MODELS, STATUS_ORIGIN, *extra_connect]
    directives = {
        "default-src": ["'self'"],
        # 'wasm-unsafe-eval' lets ONNX Runtime Web compile WebAssembly; no string eval is allowed.
        "script-src": ["'self'", SEMANTIC_SEARCH_SCRIPT, "'wasm-unsafe-eval'"],
        # Charts and the queue set dynamic widths through style attributes.
        "style-src": ["'self'", "'unsafe-inline'"],
        "img-src": ["'self'", "data:", "blob:"],
        "font-src": ["'self'"],
        "connect-src": list(dict.fromkeys(connect)),
        "worker-src": ["'self'", "blob:"],
        "object-src": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
        # The Hugging Face Space page shows the app in an iframe.
        "frame-ancestors": list(EMBEDDERS),
    }
    return "; ".join(f"{name} {' '.join(values)}" for name, values in directives.items())


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}

STATIC_SUFFIXES = (".js", ".css", ".woff2", ".svg")


def cache_control(path: str, query: str) -> str | None:
    """API answers are never cached; versioned static assets are immutable."""
    if path.startswith(("/v1/", "/ready", "/health", "/metrics")):
        return "no-store"
    if path.endswith(STATIC_SUFFIXES) and "v=" in query:
        return "public, max-age=31536000, immutable"
    if path.endswith(STATIC_SUFFIXES):
        return "public, max-age=3600"
    if path == "/" or path.endswith((".html", ".json")):
        return "no-cache"
    return None


def client_address(request: Request, proxy_hops: int) -> str:
    """Address of the visitor as recorded by the nearest ``proxy_hops`` trusted proxies.

    Proxies append to X-Forwarded-For, so entries on the right were written by
    infrastructure and entries on the left can be forged by the client. With one
    trusted proxy the right-most entry is the address that proxy saw.
    """
    peer = request.client.host if request.client else "unknown"
    if proxy_hops <= 0:
        return peer
    entries = [part.strip() for part in request.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    return entries[-proxy_hops] if len(entries) >= proxy_hops else peer


class KeyTracker:
    """Counts distinct rate-limit keys seen in a sliding window, never exposing them."""

    def __init__(self, window_seconds: float = 3600, max_keys: int = 50_000):
        self.window = window_seconds
        self.max_keys = max_keys
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    def touch(self, key: str, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        with self._lock:
            self._seen[key] = now
            if len(self._seen) > self.max_keys:
                self._prune(now)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window
        self._seen = {k: t for k, t in self._seen.items() if t >= cutoff}

    def count(self, now: float | None = None) -> int:
        now = time.monotonic() if now is None else now
        with self._lock:
            self._prune(now)
            return len(self._seen)


class ClientKeys:
    """Limiter key function: a salted digest of the visitor address, unique per process."""

    def __init__(self, proxy_hops: int, tracker: KeyTracker | None = None):
        self.proxy_hops = proxy_hops
        self.tracker = tracker or KeyTracker()
        self._salt = secrets.token_bytes(32)

    def digest(self, address: str) -> str:
        return hmac.new(self._salt, address.encode(), hashlib.sha256).hexdigest()[:24]

    def __call__(self, request: Request) -> str:
        key = self.digest(client_address(request, self.proxy_hops))
        self.tracker.touch(key)
        return key
