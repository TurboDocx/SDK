"""
TurboWebhooks Module Tests

The SDK is locked to a single webhook per org named `signature`. No method
takes a `name` parameter — every route hits `/api/webhooks/signature[/...]`.

Mocks _get_client() to return a MagicMock whose async verb methods are
AsyncMocks. Pattern matches test_turbopartner.py.
"""

import hmac
import os
from hashlib import sha256
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from turbodocx_sdk import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    TurboWebhooks,
    ValidationError,
    verify_webhook_signature,
    WEBHOOK_EVENTS,
    WEBHOOK_EVENT_COMPLETED,
    WEBHOOK_EVENT_FINALIZATION_FAILED,
    WEBHOOK_EVENT_RECIPIENT_SIGNED,
    WEBHOOK_EVENT_SENT,
    WEBHOOK_EVENT_SIGNED,
    WEBHOOK_EVENT_VIEWED,
    WEBHOOK_EVENT_VOIDED,
)


API_KEY = "TDX-test-key-abc123"
ORG_ID = "org-uuid-test"


def _reset():
    """Reset the module's static client between tests."""
    TurboWebhooks._client = None
    for var in ("TURBODOCX_API_KEY", "TURBODOCX_ORG_ID"):
        os.environ.pop(var, None)


# ============================================
# CONFIGURATION
# ============================================


class TestConfigure:
    def setup_method(self):
        _reset()

    def test_configure_sets_skip_sender_validation(self):
        TurboWebhooks.configure(api_key=API_KEY, org_id=ORG_ID)
        # No ValidationError raised despite no sender_email = skip_sender_validation worked
        assert TurboWebhooks._client is not None

    def test_configure_with_custom_base_url(self):
        TurboWebhooks.configure(
            api_key=API_KEY,
            org_id=ORG_ID,
            base_url="http://localhost:3000",
        )
        assert TurboWebhooks._client.base_url == "http://localhost:3000"

    def test_configure_without_api_key_raises(self):
        with pytest.raises(AuthenticationError, match="API key"):
            TurboWebhooks.configure(api_key=None, org_id=ORG_ID)

    def test_configure_without_org_id_raises(self):
        with pytest.raises(AuthenticationError, match="Organization"):
            TurboWebhooks.configure(api_key=API_KEY, org_id=None)


class TestLazyAutoConfigure:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_get_client_auto_configures_from_env(self):
        os.environ["TURBODOCX_API_KEY"] = "TDX-env-key"
        os.environ["TURBODOCX_ORG_ID"] = "env-org-id"

        client = TurboWebhooks._get_client()

        assert client is not None
        assert client.api_key == "TDX-env-key"
        assert client.org_id == "env-org-id"

    def test_get_client_raises_when_no_env(self):
        with pytest.raises(RuntimeError, match="not configured"):
            TurboWebhooks._get_client()


# ============================================
# CRUD — always hits /api/webhooks/signature
# ============================================


class TestCreateWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_create_webhook_injects_signature_name_and_unwraps_envelope(self):
        envelope = {
            "data": {"id": "wh-1", "secret": "whsec_abc123"},
            "message": "Webhook created successfully.",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.create_webhook(
                urls=["https://example.com/sink"],
                events=["signature.document.completed"],
            )

            assert result == {"id": "wh-1", "secret": "whsec_abc123"}
            mock_client.post.assert_called_once_with(
                "/api/webhooks",
                data={
                    "name": "signature",
                    "urls": ["https://example.com/sink"],
                    "events": ["signature.document.completed"],
                },
            )


class TestGetWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_get_webhook(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(
                return_value={
                    "id": "wh-1",
                    "name": "signature",
                    "deliveryStats": {"totalDeliveries": 0},
                    "availableEvents": ["signature.document.completed"],
                }
            )
            mock_get.return_value = mock_client

            result = await TurboWebhooks.get_webhook()

            assert result["deliveryStats"]["totalDeliveries"] == 0
            mock_client.get.assert_called_once_with("/api/webhooks/signature")


class TestUpdateWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_update_webhook_unwraps_envelope(self):
        envelope = {
            "data": {"id": "wh-1", "name": "signature", "isActive": False},
            "message": "Webhook updated successfully",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.patch = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.update_webhook(is_active=False)

            assert result["isActive"] is False
            mock_client.patch.assert_called_once_with(
                "/api/webhooks/signature", data={"isActive": False}
            )


class TestDeleteWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_delete_webhook(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.delete = AsyncMock(
                return_value={"message": "Webhook deleted successfully"}
            )
            mock_get.return_value = mock_client

            result = await TurboWebhooks.delete_webhook()

            assert "deleted" in result["message"].lower()
            mock_client.delete.assert_called_once_with("/api/webhooks/signature")


# ============================================
# TEST / NOTIFY
# ============================================


class TestTestWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_test_webhook_unwraps_envelope(self):
        envelope = {
            "data": {"deliveries": [], "summary": {"total": 1, "successful": 1, "failed": 0}},
            "message": "Test webhook sent successfully to all URLs",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.test_webhook(
                event_type="signature.document.completed",
                payload={"documentId": "doc-1"},
            )

            assert result["summary"]["successful"] == 1
            mock_client.post.assert_called_once_with(
                "/api/webhooks/signature/test",
                data={
                    "eventType": "signature.document.completed",
                    "payload": {"documentId": "doc-1"},
                },
            )


class TestNotifyWebhook:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_notify_webhook_unwraps_envelope(self):
        envelope = {
            "data": {"deliveries": [], "summary": {"total": 1, "successful": 1, "failed": 0}},
            "message": "Manual notification sent successfully to all URLs",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.notify_webhook(
                event_type="signature.document.completed",
                payload={"documentId": "doc-2"},
            )

            assert result["summary"]["successful"] == 1
            mock_client.post.assert_called_once_with(
                "/api/webhooks/signature/notify",
                data={
                    "eventType": "signature.document.completed",
                    "payload": {"documentId": "doc-2"},
                },
            )


# ============================================
# DELIVERIES + REPLAY
# ============================================


class TestListDeliveries:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_list_deliveries_with_filters(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value={"results": []})
            mock_get.return_value = mock_client

            await TurboWebhooks.list_webhook_deliveries(limit=10, is_delivered=False)

            called_with = mock_client.get.call_args[0][0]
            assert called_with.startswith("/api/webhooks/signature/deliveries?")
            assert "limit=10" in called_with
            assert "isDelivered=false" in called_with


class TestReplayDelivery:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_replay_unwraps_envelope(self):
        envelope = {
            "data": {"id": "delivery-1", "httpStatus": 200, "message": "Delivery replayed"},
            "message": "Delivery replayed",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.replay_webhook_delivery("delivery-1")

            assert result["httpStatus"] == 200
            mock_client.post.assert_called_once_with(
                "/api/webhooks/signature/replay", data={"deliveryId": "delivery-1"}
            )


# ============================================
# SECRET ROTATION + STATS
# ============================================


class TestRegenerateSecret:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_regenerate_unwraps_envelope(self):
        envelope = {
            "data": {
                "id": "wh-1",
                "secret": "whsec_newRotated",
                "regeneratedAt": "2026-05-13T12:00:00Z",
                "message": "Webhook secret regenerated successfully.",
            },
            "message": "Webhook secret regenerated successfully.",
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=envelope)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.regenerate_webhook_secret()

            assert result["secret"] == "whsec_newRotated"
            mock_client.post.assert_called_once_with(
                "/api/webhooks/signature/regenerate", data=None
            )


class TestWebhookStats:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_stats_with_days(self):
        stats_response = {
            "webhook": {"id": "wh-1", "name": "signature"},
            "period": {"days": 7, "from": "2026-05-06", "to": "2026-05-13"},
            "summary": {
                "totalDeliveries": 100,
                "successRate": 95,
                "avgResponseTime": 234,
            },
            "eventBreakdown": [],
        }
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=stats_response)
            mock_get.return_value = mock_client

            result = await TurboWebhooks.get_webhook_stats(days=7)

            assert result["summary"]["successRate"] == 95
            assert result["period"]["from"] == "2026-05-06"
            mock_client.get.assert_called_once_with("/api/webhooks/signature/stats?days=7")


# ============================================
# ERROR PROPAGATION
# ============================================


class TestErrorPropagation:
    def setup_method(self):
        _reset()

    @pytest.mark.asyncio
    async def test_propagates_authentication_error_on_401(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(side_effect=AuthenticationError("Invalid API key"))
            mock_get.return_value = mock_client

            with pytest.raises(AuthenticationError):
                await TurboWebhooks.get_webhook()

    @pytest.mark.asyncio
    async def test_propagates_authorization_error_on_403(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(side_effect=AuthorizationError("Forbidden"))
            mock_get.return_value = mock_client

            with pytest.raises(AuthorizationError):
                await TurboWebhooks.get_webhook()

    @pytest.mark.asyncio
    async def test_propagates_not_found_error_on_404(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(side_effect=NotFoundError("Webhook not found"))
            mock_get.return_value = mock_client

            with pytest.raises(NotFoundError):
                await TurboWebhooks.get_webhook()

    @pytest.mark.asyncio
    async def test_propagates_validation_error_on_400(self):
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(
                side_effect=ValidationError("All webhook URLs must use HTTPS")
            )
            mock_get.return_value = mock_client

            with pytest.raises(ValidationError):
                await TurboWebhooks.create_webhook(
                    urls=["http://insecure.example.com"],
                    events=["signature.document.completed"],
                )

    @pytest.mark.asyncio
    async def test_create_webhook_propagates_conflict_error_on_409(self):
        """Backend returns 409 when a webhook with the same name already exists."""
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(
                side_effect=ConflictError(
                    "Webhook with this name already exists", 409, "CONFLICT"
                )
            )
            mock_get.return_value = mock_client

            with pytest.raises(ConflictError) as exc_info:
                await TurboWebhooks.create_webhook(
                    urls=["https://example.com/sink"],
                    events=["signature.document.completed"],
                )
            assert exc_info.value.status_code == 409

    @pytest.mark.asyncio
    async def test_update_webhook_propagates_conflict_error_on_409(self):
        """Backend returns 409 when an update would conflict with another webhook name."""
        with patch.object(TurboWebhooks, "_get_client") as mock_get:
            mock_client = MagicMock()
            mock_client.patch = AsyncMock(
                side_effect=ConflictError(
                    "Webhook name conflict", 409, "CONFLICT"
                )
            )
            mock_get.return_value = mock_client

            with pytest.raises(ConflictError) as exc_info:
                await TurboWebhooks.update_webhook(is_active=False)
            assert exc_info.value.status_code == 409


# ============================================
# HMAC HELPER
# ============================================


class TestVerifyWebhookSignature:
    SECRET = "whsec_test_secret_xyz"
    BODY = '{"event":"signature.document.completed","documentId":"doc-1"}'
    NOW_SECONDS = 1747000000
    TIMESTAMP = str(NOW_SECONDS)

    def _sign(self, body, timestamp, secret):
        signed = f"{timestamp}.{body}".encode("utf-8")
        return "sha256=" + hmac.new(secret.encode("utf-8"), signed, sha256).hexdigest()

    def test_accepts_valid_signature_within_window(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS
        )

    def test_rejects_tampered_body(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(
            self.BODY + "tampered", sig, self.TIMESTAMP, self.SECRET,
            now=lambda: self.NOW_SECONDS,
        )

    def test_rejects_tampered_timestamp(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(
            self.BODY, sig, str(self.NOW_SECONDS + 1), self.SECRET,
            now=lambda: self.NOW_SECONDS + 1,
        )

    def test_rejects_stale_timestamp(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET,
            now=lambda: self.NOW_SECONDS + 301,
        )

    def test_rejects_future_timestamp(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET,
            now=lambda: self.NOW_SECONDS - 301,
        )

    def test_zero_tolerance_disables_check(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET,
            tolerance_seconds=0,
            now=lambda: self.NOW_SECONDS + 99999,
        )

    @pytest.mark.parametrize("tolerance_seconds", [-1, -300, -0.5])
    @pytest.mark.parametrize("offset", [0, 99999])
    def test_negative_tolerance_fails_closed(self, tolerance_seconds, offset):
        # A negative tolerance used to skip the window check (`> 0`), accepting any replayed delivery
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET,
            tolerance_seconds=tolerance_seconds, now=lambda: self.NOW_SECONDS + offset,
        ) is False

    @pytest.mark.parametrize("suffix", ["abc", ".9"])
    def test_rejects_timestamp_with_trailing_junk(self, suffix):
        ts = self.TIMESTAMP + suffix
        sig = self._sign(self.BODY, ts, self.SECRET)
        assert verify_webhook_signature(self.BODY, sig, ts, self.SECRET, now=lambda: self.NOW_SECONDS) is False

    @pytest.mark.parametrize("ts", [" 1747000000", "1747000000 ", "1_747_000_000", "+1747000000"])
    def test_rejects_timestamp_that_is_not_all_digits(self, ts):
        # int() accepts surrounding whitespace, underscores and "+"; the JS and PHP helpers don't
        sig = self._sign(self.BODY, ts, self.SECRET)
        assert verify_webhook_signature(self.BODY, sig, ts, self.SECRET, now=lambda: self.NOW_SECONDS) is False

    def test_rejects_missing_signature(self):
        assert not verify_webhook_signature(self.BODY, "", self.TIMESTAMP, self.SECRET)

    def test_rejects_missing_timestamp(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(self.BODY, sig, "", self.SECRET)

    def test_rejects_missing_secret(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(self.BODY, sig, self.TIMESTAMP, "")

    def test_rejects_non_numeric_timestamp(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert not verify_webhook_signature(
            self.BODY, sig, "not-a-number", self.SECRET, now=lambda: self.NOW_SECONDS,
        )

    def test_rejects_length_mismatched_signature(self):
        assert not verify_webhook_signature(
            self.BODY, "sha256=short", self.TIMESTAMP, self.SECRET,
            now=lambda: self.NOW_SECONDS,
        )

    # Malformed headers must return False, never raise: a receiver should answer 401, not 500.
    @pytest.mark.parametrize("signature_header", [
        "sha256=\u00e9",                       # non-ASCII (hmac.compare_digest raised TypeError on str)
        "sha256=" + "\u00e9" * 32,             # non-ASCII, same UTF-8 byte length as a real signature
        "sha256=\ud800",                       # lone surrogate (can't be UTF-8 encoded)
        12345,                                  # not a string at all
    ])
    def test_rejects_malformed_signature_header_without_raising(self, signature_header):
        assert verify_webhook_signature(
            self.BODY, signature_header, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS,
        ) is False

    def test_rejects_unencodable_body_or_secret_without_raising(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY + "\ud800", sig, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS,
        ) is False
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, "secret\ud800", now=lambda: self.NOW_SECONDS,
        ) is False

    @pytest.mark.parametrize("as_bytes", [bytes, bytearray, memoryview])
    def test_accepts_every_header_and_the_secret_as_raw_bytes(self, as_bytes):
        # A raw ASGI/WSGI receiver hands over header bytes; the timestamp used to be signed as "b'...'"
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        raw = lambda text: as_bytes(text.encode("ascii"))
        assert verify_webhook_signature(
            self.BODY, raw(sig), raw(self.TIMESTAMP), raw(self.SECRET), now=lambda: self.NOW_SECONDS,
        ) is True
        assert verify_webhook_signature(
            self.BODY, raw(sig), raw(self.TIMESTAMP), raw(self.SECRET), tolerance_seconds=0,
        ) is True

    def test_rejects_non_ascii_bytes_timestamp_without_raising(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, "1747000000é".encode("utf-8"), self.SECRET, tolerance_seconds=0,
        ) is False

    def test_accepts_secret_as_bytes(self):
        # e.g. a secret read from os.environb or a vault client; used to raise, then silently failed
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET.encode("utf-8"), now=lambda: self.NOW_SECONDS,
        ) is True

    def test_accepts_valid_signature_header_as_bytes(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig.encode("ascii"), self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS,
        ) is True

    @pytest.mark.parametrize("tolerance_seconds", [None, "300", float("nan")])
    def test_rejects_invalid_tolerance_without_raising(self, tolerance_seconds):
        # None / str raised TypeError on the `> 0` comparison; NaN silently disabled the window
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET,
            tolerance_seconds=tolerance_seconds, now=lambda: self.NOW_SECONDS,
        ) is False

    @pytest.mark.parametrize("now_value", [None, "1747000000", float("nan")])
    def test_rejects_invalid_now_result_without_raising(self, now_value):
        # A str now() raised TypeError on the subtraction; NaN made the window check always pass
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET, now=lambda: now_value,
        ) is False

    def test_accepts_float_now_result(self):
        # time.time() returns a float; it is a valid clock
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY, sig, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS + 0.5,
        ) is True

    @pytest.mark.parametrize("raw_body", [None, 12345])
    def test_rejects_non_bytes_like_body_without_raising(self, raw_body):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            raw_body, sig, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS,
        ) is False

    def test_does_not_swallow_errors_from_the_hmac_computation(self, monkeypatch):
        # Only bad input fails closed; a genuine bug in the HMAC step must surface, not become False
        import importlib

        # importlib, because the utils package re-exports the function under the module's name
        module = importlib.import_module("turbodocx_sdk.utils.verify_webhook_signature")

        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)

        def broken_hmac(*_args, **_kwargs):
            raise TypeError("bug inside the HMAC step")

        monkeypatch.setattr(module.hmac, "new", broken_hmac)
        with pytest.raises(TypeError, match="bug inside the HMAC step"):
            verify_webhook_signature(self.BODY, sig, self.TIMESTAMP, self.SECRET, now=lambda: self.NOW_SECONDS)

    def test_accepts_bytes_body(self):
        sig = self._sign(self.BODY, self.TIMESTAMP, self.SECRET)
        assert verify_webhook_signature(
            self.BODY.encode("utf-8"), sig, self.TIMESTAMP, self.SECRET,
            now=lambda: self.NOW_SECONDS,
        )


# ============================================
# WEBHOOK EVENT CONSTANTS
# ============================================


class TestWebhookEventConstants:
    """Drift guard: if the backend adds an event, WEBHOOK_EVENTS must grow with it."""

    def setup_method(self):
        _reset()

    EXPECTED = (
        "signature.document.sent",
        "signature.document.viewed",
        "signature.document.recipient_signed",
        "signature.document.signed",
        "signature.document.completed",
        "signature.document.finalization_failed",
        "signature.document.voided",
    )

    def test_webhook_events_contains_exactly_the_seven_wire_strings(self):
        assert WEBHOOK_EVENTS == self.EXPECTED
        assert len(WEBHOOK_EVENTS) == 7

    def test_each_named_constant_maps_to_its_wire_string(self):
        assert WEBHOOK_EVENT_SENT == "signature.document.sent"
        assert WEBHOOK_EVENT_VIEWED == "signature.document.viewed"
        assert WEBHOOK_EVENT_RECIPIENT_SIGNED == "signature.document.recipient_signed"
        assert WEBHOOK_EVENT_SIGNED == "signature.document.signed"
        assert WEBHOOK_EVENT_COMPLETED == "signature.document.completed"
        assert WEBHOOK_EVENT_FINALIZATION_FAILED == "signature.document.finalization_failed"
        assert WEBHOOK_EVENT_VOIDED == "signature.document.voided"

    @pytest.mark.asyncio
    async def test_create_webhook_still_accepts_a_raw_event_string(self):
        """Non-breaking: events is List[str], not a closed enum."""
        mock_client = MagicMock()
        mock_client.post = AsyncMock(return_value={"data": {"id": "wh_1", "secret": "s"}})

        with patch.object(TurboWebhooks, "_get_client", return_value=mock_client):
            await TurboWebhooks.create_webhook(
                urls=["https://example.com/hook"],
                # An event the SDK has never heard of — still sent verbatim.
                events=["signature.document.some_future_event"],
            )

        mock_client.post.assert_called_once_with(
            "/api/webhooks",
            data={
                "name": "signature",
                "urls": ["https://example.com/hook"],
                "events": ["signature.document.some_future_event"],
            },
        )


# ============================================
# PAYLOAD VERSIONS + EVENT CATALOG
# ============================================


class TestPayloadVersions:
    URLS = ["https://example.com/hook"]
    EVENTS = ["quote.accepted"]

    def setup_method(self):
        _reset()

    @staticmethod
    def _mock_client():
        client = MagicMock()
        client.post = AsyncMock(return_value={"data": {"id": "wh_1", "secret": "s"}})
        client.patch = AsyncMock(return_value={"data": {}})
        return client

    @pytest.mark.asyncio
    async def test_omits_legacy_format_when_unset(self):
        client = self._mock_client()
        with patch.object(TurboWebhooks, "_get_client", return_value=client):
            await TurboWebhooks.create_webhook(urls=self.URLS, events=self.EVENTS)
            await TurboWebhooks.update_webhook(is_active=True)

        assert "legacyFormat" not in client.post.call_args.kwargs["data"]
        assert "legacyFormat" not in client.patch.call_args.kwargs["data"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("legacy_format", [False, True])
    async def test_sends_legacy_format_when_set(self, legacy_format):
        client = self._mock_client()
        with patch.object(TurboWebhooks, "_get_client", return_value=client):
            await TurboWebhooks.create_webhook(self.URLS, self.EVENTS, legacy_format)
            await TurboWebhooks.update_webhook(legacy_format=legacy_format)

        assert client.post.call_args.kwargs["data"] == {
            "name": "signature",
            "urls": self.URLS,
            "events": self.EVENTS,
            "legacyFormat": legacy_format,
        }
        assert client.patch.call_args.kwargs["data"] == {"legacyFormat": legacy_format}

    @pytest.mark.asyncio
    async def test_get_webhook_reads_legacy_format_back(self):
        client = MagicMock()
        client.get = AsyncMock(return_value={"legacyFormat": False})
        with patch.object(TurboWebhooks, "_get_client", return_value=client):
            webhook = await TurboWebhooks.get_webhook()

        assert webhook["legacyFormat"] is False

    @pytest.mark.asyncio
    async def test_list_webhook_events_returns_products(self):
        products = [{"key": "turboquote", "label": "TurboQuote", "events": [{"name": "quote.accepted"}]}]
        client = MagicMock()
        client.get = AsyncMock(return_value={"products": products})
        with patch.object(TurboWebhooks, "_get_client", return_value=client):
            result = await TurboWebhooks.list_webhook_events()

        assert result == products
        client.get.assert_called_once_with("/api/webhooks/events")
