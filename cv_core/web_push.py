"""Web push: one notification to one browser's push subscription.

Both services send alerts (the backend's pickups, lanes, late scratches and Dime's pause; the data
platform's lineup alerts and daily actions), so the one sender lives here. It is a thin layer over
pywebpush: it signs with the app's VAPID key, encrypts the payload for the subscription and posts it
to the browser vendor's push service (Apple's, Google's, Mozilla's), then says what became of it.

A push service answering 404 or 410 means the subscription is gone for good (the user turned
notifications off, uninstalled the app or cleared the site): `PushOutcome.gone` tells the caller to
drop its stored row. Anything else that fails may be passing, so the row stays.

The key is one P-256 pair. Only the private half is configured (`VAPID_PRIVATE_KEY`, the 32-byte
scalar in base64url, as `generate_vapid_keys` prints it); the browser's `applicationServerKey` is
derived from it (`vapid_public_key`), so the two halves can't drift apart.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Optional

# The payload a push service carries is capped near 4 KB after encryption; a notification needs far
# less, and text past this is cut with an ellipsis.
MAX_BODY_CHARS = 240
MAX_TITLE_CHARS = 120
# How long a push service keeps a message for a device that is offline. An alert is about today's
# lineup, so a day is long enough and a stale one never arrives the next morning.
DEFAULT_TTL_SECONDS = 12 * 3600
# Push services drop the connection on a slow sender; one device never holds an alert run up long.
DEFAULT_TIMEOUT_SECONDS = 10.0
GONE_STATUSES = frozenset({404, 410})
# The browser vendors' push services, by host: a subscription's endpoint is a URL the browser hands
# over, and the server posts to it, so only these hosts are taken (anything else would let a client
# point the server at an address of its choosing). Google's serves Chrome, Android, Samsung Internet
# and Opera; Apple's Safari on iPhone, iPad and Mac; Mozilla's Firefox; Microsoft's Edge.
PUSH_SERVICE_HOSTS = ("fcm.googleapis.com", "push.apple.com", "push.services.mozilla.com", "notify.windows.com")


@dataclass(frozen=True)
class PushOutcome:
    """What became of one push. `gone` means drop the subscription; `status` is the push service's
    HTTP status (None when the request never got an answer)."""

    ok: bool
    status: Optional[int] = None
    gone: bool = False
    error: Optional[str] = None


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@lru_cache(maxsize=4)
def _vapid(private_key: str):
    from py_vapid import Vapid

    return Vapid.from_string(private_key=private_key.strip())


def vapid_public_key(private_key: str) -> str:
    """The public half of the VAPID pair as the browser takes it (`applicationServerKey`): the
    uncompressed P-256 point, base64url without padding."""
    from cryptography.hazmat.primitives import serialization

    point = _vapid(private_key).public_key.public_bytes(
        encoding=serialization.Encoding.X962,
        format=serialization.PublicFormat.UncompressedPoint,
    )
    return _b64url(point)


def generate_vapid_keys() -> tuple[str, str]:
    """A new (private, public) pair, each base64url: the private half is the 32-byte scalar that
    `VAPID_PRIVATE_KEY` holds. For the one-time setup; nothing calls it at run time."""
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    private = _b64url(key.private_numbers().private_value.to_bytes(32, "big"))
    return private, vapid_public_key(private)


def is_push_endpoint(endpoint: str) -> bool:
    """Whether an endpoint is an https URL on a known push service (PUSH_SERVICE_HOSTS: the host or
    a subdomain of it, on the default port)."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(str(endpoint))
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme != "https" or not host or port not in (None, 443) or parts.username or parts.password:
        return False
    return any(host == known or host.endswith("." + known) for known in PUSH_SERVICE_HOSTS)


def _cut(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def app_path(url: str) -> str:
    """``url`` when it is a path on the app's own origin, else ``"/"``. A browser reads ``//host/x``
    and ``/\\host/x`` (and tabs or newlines inside either) as another site, so a path must start with
    one ``/`` and hold no backslash, whitespace or control character."""
    if not isinstance(url, str) or not url.startswith("/") or url[1:2] in ("/", "\\"):
        return "/"
    if "\\" in url or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in url):
        return "/"
    return url


def notification_payload(title: str, body: str, url: str = "/", tag: Optional[str] = None,
                         **extra: Any) -> dict[str, Any]:
    """The JSON the app's service worker reads: a title, a line of body, the page a tap opens (a path
    on the app's own origin) and an optional tag (a newer notification with the same tag replaces the
    older one on the device). Extra keys ride along for the page."""
    payload: dict[str, Any] = {
        "title": _cut(title, MAX_TITLE_CHARS),
        "body": _cut(body, MAX_BODY_CHARS),
        "url": app_path(url),
    }
    if tag:
        payload["tag"] = tag
    payload.update({k: v for k, v in extra.items() if v is not None})
    return payload


def send_push(
    endpoint: str,
    p256dh: str,
    auth: str,
    payload: dict[str, Any],
    *,
    private_key: str,
    subject: str,
    ttl: int = DEFAULT_TTL_SECONDS,
    urgency: str = "high",
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> PushOutcome:
    """Send one notification to one subscription. Never raises: every failure is an outcome.

    Args:
        endpoint, p256dh, auth: the browser's PushSubscription (its endpoint and its two keys).
        payload: what the service worker shows (`notification_payload`).
        private_key: the VAPID private key (base64url scalar, or base64 DER).
        subject: who sends, for the push service to contact: an https URL or a mailto: address.
    """
    if not is_push_endpoint(endpoint):
        # Never posted to: a stored row with such an endpoint is dropped like a gone one
        return PushOutcome(ok=False, gone=True, error="not a push service endpoint")
    try:
        from pywebpush import WebPushException, webpush
    except ImportError as exc:  # the consumer didn't install pywebpush
        return PushOutcome(ok=False, error=f"pywebpush is not installed: {exc}")

    try:
        vapid = _vapid(private_key)
    except Exception as exc:  # a malformed key: every push fails the same way
        return PushOutcome(ok=False, error=f"VAPID key unreadable: {type(exc).__name__}")

    try:
        response = webpush(
            subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
            data=json.dumps(payload, separators=(",", ":")),
            vapid_private_key=vapid,
            vapid_claims={"sub": subject},
            ttl=ttl,
            headers={"Urgency": urgency},
            timeout=timeout,
        )
    except WebPushException as exc:
        status = getattr(exc.response, "status_code", None)
        return PushOutcome(ok=False, status=status, gone=status in GONE_STATUSES,
                           error=_cut(exc.message, 300))
    except Exception as exc:  # the connection, a malformed subscription's keys
        return PushOutcome(ok=False, error=_cut(f"{type(exc).__name__}: {exc}", 300))
    return PushOutcome(ok=True, status=getattr(response, "status_code", None))
