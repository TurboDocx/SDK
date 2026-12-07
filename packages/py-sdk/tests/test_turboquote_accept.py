"""
TurboQuote accept_quote ("Mark as accepted") tests (py-sdk).

Mirrors the js-sdk turboquote-accept suite case-for-case, per the cross-SDK test-parity rule.
"""

import pytest
from unittest.mock import AsyncMock

from turbodocx_sdk import (
    TurboQuote,
    ConflictError,
    ValidationError,
    NotFoundError,
    QuoteAlreadyAcceptedError,
    QuoteNotSignedError,
)


class TestAcceptQuote:
    @pytest.fixture(autouse=True)
    def setup(self):
        TurboQuote._client = None
        self.mock_client = AsyncMock()
        TurboQuote._client = self.mock_client
        yield
        TurboQuote._client = None

    @pytest.mark.asyncio
    async def test_posts_empty_body_and_unwraps_quote(self):
        self.mock_client.post.return_value = {
            "result": {"id": "q-1", "status": "accepted", "acceptedAfterExpiry": True, "acceptedBy": "u-1"},
            "message": "Quote marked as accepted",
        }

        quote = await TurboQuote.accept_quote("q-1")

        self.mock_client.post.assert_called_once_with("/v1/quotes/q-1/accept", {})
        assert quote["status"] == "accepted"
        assert quote["acceptedAfterExpiry"] is True
        assert quote["acceptedBy"] == "u-1"

    @pytest.mark.asyncio
    async def test_already_accepted_is_typed_conflict(self):
        self.mock_client.post.side_effect = ConflictError("already", 409, "QUOTE_ALREADY_ACCEPTED")

        with pytest.raises(QuoteAlreadyAcceptedError) as exc:
            await TurboQuote.accept_quote("q-1")

        assert isinstance(exc.value, ConflictError)
        assert exc.value.code == "QUOTE_ALREADY_ACCEPTED"
        assert exc.value.status_code == 409

    @pytest.mark.asyncio
    async def test_not_signed_is_typed_validation_error(self):
        self.mock_client.post.side_effect = ValidationError("not signed", 400, "QUOTE_NOT_SIGNED")

        with pytest.raises(QuoteNotSignedError) as exc:
            await TurboQuote.accept_quote("q-1")

        assert isinstance(exc.value, ValidationError)
        assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_other_errors_pass_through(self):
        not_found = NotFoundError("Quote not found", 404, "QUOTE_NOT_FOUND")
        self.mock_client.post.side_effect = not_found
        with pytest.raises(NotFoundError) as exc:
            await TurboQuote.accept_quote("q-1")
        assert exc.value is not_found

        other = ValidationError("nope", 400, "CANNOT_ACCEPT_QUOTE")
        self.mock_client.post.side_effect = other
        with pytest.raises(ValidationError) as exc:
            await TurboQuote.accept_quote("q-1")
        assert exc.value is other and not isinstance(exc.value, QuoteNotSignedError)
