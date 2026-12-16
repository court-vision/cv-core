"""The web push sender, end to end: what leaves for the push service is encrypted for the browser's
subscription (the browser's own keys open it) and signed with the app's VAPID key (its derived public
half checks it). Only the HTTP post is replaced."""

import base64
import json

import http_ece
import pytest
import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from py_vapid import Vapid

from cv_core import web_push
from cv_core.web_push import (
    PushOutcome,
    generate_vapid_keys,
    is_push_endpoint,
    notification_payload,
    send_push,
    vapid_public_key,
)

ENDPOINT = "https://web.push.apple.com/QGuQyavXutnMH8iP1TkDS"
SUBJECT = "https://www.courtvision.dev"


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@pytest.fixture
def browser():
    """A browser's push subscription: its key pair (p256dh) and auth secret."""
    key = ec.generate_private_key(ec.SECP256R1())
    p256dh = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    auth = b"0123456789abcdef"
    return key, b64(p256dh), b64(auth)


class FakeResponse:
    def __init__(self, status: int, text: str = ""):
        self.status_code = status
        self.reason = "Gone" if status == 410 else "OK"
        self.text = text
        self.headers = {}


@pytest.fixture
def post(monkeypatch):
    """Capture the post to the push service and answer with `post.status`."""
    calls = []

    def fake_post(url, data=None, headers=None, timeout=None, **_):
        calls.append({"url": url, "data": data, "headers": headers, "timeout": timeout})
        return FakeResponse(fake_post.status)

    fake_post.status = 201
    fake_post.calls = calls
    monkeypatch.setattr(requests, "post", fake_post)
    return fake_post


@pytest.mark.unit
class TestKeys:
    def test_generated_pair_is_a_p256_point_and_its_scalar(self):
        private, public = generate_vapid_keys()
        assert len(unb64(private)) == 32
        point = unb64(public)
        assert len(point) == 65 and point[0] == 4
        assert vapid_public_key(private) == public

    def test_public_half_matches_py_vapid(self):
        vapid = Vapid()
        vapid.generate_keys()
        scalar = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
        expected = vapid.public_key.public_bytes(serialization.Encoding.X962,
                                                 serialization.PublicFormat.UncompressedPoint)
        assert vapid_public_key(b64(scalar)) == b64(expected)


@pytest.mark.unit
class TestPayload:
    def test_cuts_long_text_and_keeps_a_path(self):
        payload = notification_payload("T" * 200, "word " * 100, url="/home", tag="lineup:21")
        assert len(payload["title"]) == web_push.MAX_TITLE_CHARS and payload["title"].endswith("…")
        assert len(payload["body"]) <= web_push.MAX_BODY_CHARS and payload["body"].endswith("…")
        assert payload["url"] == "/home" and payload["tag"] == "lineup:21"

    def test_never_points_off_the_app(self):
        assert notification_payload("t", "b", url="https://example.com/x")["url"] == "/"

    @pytest.mark.parametrize("url", [
        "//evil.example/x", "/\\evil.example/x", "/\\/evil.example/x", "/home\\..\\x",
        "/\t/evil.example/x", "/\n/evil.example", "/home x", "/home\x7f", "", "home",
    ])
    def test_a_path_another_site_could_hide_behind_falls_back_to_home(self, url):
        assert notification_payload("t", "b", url=url)["url"] == "/"

    @pytest.mark.parametrize("url", ["/", "/home", "/account?v=automation", "/week#today"])
    def test_a_plain_path_on_the_app_is_kept(self, url):
        assert notification_payload("t", "b", url=url)["url"] == url

    def test_extra_keys_ride_along_and_none_is_left_out(self):
        payload = notification_payload("t", "b", team_id=21, kind=None)
        assert payload["team_id"] == 21 and "kind" not in payload


@pytest.mark.unit
class TestSend:
    def test_the_browser_opens_it_and_the_signature_checks(self, browser, post):
        private, public = generate_vapid_keys()
        key, p256dh, auth = browser
        payload = notification_payload("Lineup set for Wemby's Team", "Start Victor Wembanyama at C", url="/home")

        outcome = send_push(ENDPOINT, p256dh, auth, payload, private_key=private, subject=SUBJECT, ttl=600)

        assert outcome == PushOutcome(ok=True, status=201)
        (call,) = post.calls
        assert call["url"] == ENDPOINT
        headers = call["headers"]
        assert headers["ttl"] == "600" and headers["Urgency"] == "high"
        assert headers["content-encoding"] == "aes128gcm"
        # The body opens with the browser's private key and auth secret
        plain = http_ece.decrypt(call["data"], private_key=key, auth_secret=unb64(auth), version="aes128gcm")
        assert json.loads(plain) == payload
        # The JWT is signed by the key whose public half the browser was given
        scheme, rest = headers["Authorization"].split(" ", 1)
        assert scheme == "vapid"
        parts = dict(p.strip().split("=", 1) for p in rest.split(","))
        assert parts["k"] == public
        signed, signature = parts["t"].rsplit(".", 1)
        raw = unb64(signature)
        der = utils.encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        signer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64(public))
        signer.verify(der, signed.encode(), ec.ECDSA(hashes.SHA256()))  # raises when it doesn't check
        claims = json.loads(unb64(parts["t"].split(".")[1]))
        assert claims["sub"] == SUBJECT and claims["aud"] == "https://web.push.apple.com"

    @pytest.mark.parametrize("status", [404, 410])
    def test_a_gone_subscription_says_so(self, browser, post, status):
        post.status = status
        private, _ = generate_vapid_keys()
        _, p256dh, auth = browser
        outcome = send_push(ENDPOINT, p256dh, auth, {"title": "t"}, private_key=private, subject=SUBJECT)
        assert outcome.ok is False and outcome.gone is True and outcome.status == status

    def test_a_passing_failure_keeps_the_subscription(self, browser, post):
        post.status = 429
        private, _ = generate_vapid_keys()
        _, p256dh, auth = browser
        outcome = send_push(ENDPOINT, p256dh, auth, {"title": "t"}, private_key=private, subject=SUBJECT)
        assert outcome.ok is False and outcome.gone is False and outcome.status == 429

    def test_a_connection_error_is_an_outcome(self, browser, monkeypatch):
        def boom(*_, **__):
            raise requests.ConnectionError("push service unreachable")

        monkeypatch.setattr(requests, "post", boom)
        private, _ = generate_vapid_keys()
        _, p256dh, auth = browser
        outcome = send_push(ENDPOINT, p256dh, auth, {"title": "t"}, private_key=private, subject=SUBJECT)
        assert outcome.ok is False and outcome.gone is False and "ConnectionError" in outcome.error

    def test_a_bad_key_is_an_outcome(self, browser, post):
        _, p256dh, auth = browser
        outcome = send_push(ENDPOINT, p256dh, auth, {"title": "t"}, private_key="not-a-key", subject=SUBJECT)
        assert outcome.ok is False and "VAPID key unreadable" in outcome.error
        assert post.calls == []

    def test_an_endpoint_off_the_push_services_is_never_posted_to(self, browser, post):
        private, _ = generate_vapid_keys()
        _, p256dh, auth = browser
        outcome = send_push("https://10.0.0.5/internal", p256dh, auth, {"title": "t"},
                            private_key=private, subject=SUBJECT)
        assert outcome.ok is False and outcome.gone is True
        assert post.calls == []


class TestPushEndpoints:
    @pytest.mark.parametrize("endpoint", [
        "https://web.push.apple.com/QGuQyavXutnMH8iP1TkDS",
        "https://fcm.googleapis.com/fcm/send/dEbLs6Ya:APA91b",
        "https://updates.push.services.mozilla.com/wpush/v2/gAAAAA",
        "https://wns2-par02p.notify.windows.com/w/?token=BQYAAA",
        "https://web.push.apple.com:443/x",
    ])
    def test_the_vendors_push_services(self, endpoint):
        assert is_push_endpoint(endpoint)

    @pytest.mark.parametrize("endpoint", [
        "http://web.push.apple.com/x",              # not https
        "https://web.push.apple.com:8443/x",        # another port
        "https://push.apple.com.evil.example/x",    # the name inside another host
        "https://evilpush.apple.com.example/x",
        "https://notfcm.googleapis.com.example/x",
        "https://user:pw@fcm.googleapis.com/x",     # credentials in the URL
        "https://localhost/x",
        "https://169.254.169.254/latest",
        "not a url",
        "",
    ])
    def test_anything_else(self, endpoint):
        assert not is_push_endpoint(endpoint)
