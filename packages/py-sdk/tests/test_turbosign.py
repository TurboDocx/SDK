"""
TurboSign Module Tests

Tests for TurboSign operations:
- create_signature_review_link
- send_signature
- get_status
- download
- void_document
- resend_email
- get_audit_trail
"""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from turbodocx_sdk import TurboSign, ValidationError, NotFoundError, AuthenticationError


class TestTurboSignConfigure:
    """Test TurboSign configuration"""

    def test_configure_with_api_key_and_org_id(self):
        """Should configure the client with API key and org ID"""
        TurboSign.configure(api_key="test-api-key", org_id="test-org-id", sender_email="test@example.com")
        assert TurboSign._client is not None
        assert TurboSign._client.api_key == "test-api-key"
        assert TurboSign._client.org_id == "test-org-id"

    def test_configure_with_custom_base_url(self):
        """Should configure with custom base URL"""
        TurboSign.configure(
            api_key="test-api-key",
            org_id="test-org-id",
            base_url="https://custom-api.example.com",
            sender_email="test@example.com"
        )
        assert TurboSign._client.base_url == "https://custom-api.example.com"

    def test_configure_without_org_id_does_not_raise(self):
        """Should NOT raise when org_id is missing — orgId is optional, backend returns 401 if needed"""
        TurboSign.configure(api_key="test-api-key", sender_email="test@example.com")
        assert TurboSign._client is not None
        assert TurboSign._client.org_id is None


class TestCreateSignatureReviewLink:
    """Test create_signature_review_link operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Reset client before each test"""
        TurboSign._client = None

    def mock_recipients(self):
        return [{"name": "John Doe", "email": "john@example.com", "signingOrder": 1}]

    def mock_fields(self):
        return [{
            "type": "signature",
            "page": 1,
            "x": 100,
            "y": 500,
            "width": 200,
            "height": 50,
            "recipientEmail": "john@example.com"
        }]

    @pytest.mark.asyncio
    async def test_create_signature_review_link_with_file_upload(self):
        """Should prepare document for review with file upload"""
        mock_response = {
            "success": True,
            "documentId": "doc-123",
            "status": "review_ready",
            "previewUrl": "https://preview.example.com/doc-123",
            "message": "Document prepared for review",
            "recipients": [{
                "id": "rec-1",
                "name": "John Doe",
                "email": "john@example.com",
                "status": "pending"
            }]
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.upload_file = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.create_signature_review_link(
                file=b"mock-pdf-content",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["success"] is True
            assert result["documentId"] == "doc-123"
            assert result["status"] == "review_ready"
            assert result.get("previewUrl") is not None
            assert result["recipients"][0]["id"] == "rec-1"
            assert result["recipients"][0]["email"] == "john@example.com"

    @pytest.mark.asyncio
    async def test_create_signature_review_link_with_file_url(self):
        """Should prepare document for review with file URL"""
        mock_response = {
            "success": True,
            "documentId": "doc-456",
            "status": "review_ready",
            "previewUrl": "https://preview.example.com/doc-456",
            "message": "Document prepared for review"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.create_signature_review_link(
                file_link="https://storage.example.com/contract.pdf",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["documentId"] == "doc-456"
            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "fileLink" in call_args[1]["data"]

    @pytest.mark.asyncio
    async def test_create_signature_review_link_with_deliverable_id(self):
        """Should prepare document for review with deliverable ID"""
        mock_response = {
            "success": True,
            "documentId": "doc-789",
            "status": "review_ready",
            "message": "Document prepared for review"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.create_signature_review_link(
                deliverable_id="deliverable-abc",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["documentId"] == "doc-789"
            call_args = mock_client.post.call_args
            assert "deliverableId" in call_args[1]["data"]

    @pytest.mark.asyncio
    async def test_create_signature_review_link_with_template_id(self):
        """Should prepare document for review with template ID"""
        mock_response = {
            "success": True,
            "documentId": "doc-template",
            "status": "review_ready",
            "message": "Document prepared for review"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.create_signature_review_link(
                template_id="template-xyz",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["documentId"] == "doc-template"

    @pytest.mark.asyncio
    async def test_create_signature_review_link_with_optional_fields(self):
        """Should include optional fields in request"""
        mock_response = {
            "success": True,
            "documentId": "doc-123",
            "status": "review_ready",
            "message": "Document prepared for review"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            await TurboSign.create_signature_review_link(
                file_link="https://example.com/doc.pdf",
                recipients=self.mock_recipients(),
                fields=self.mock_fields(),
                document_name="Test Contract",
                document_description="A test contract",
                sender_name="Sales Team",
                sender_email="sales@company.com",
                cc_emails=["admin@company.com", "legal@company.com"]
            )

            call_args = mock_client.post.call_args
            data = call_args[1]["data"]
            assert data.get("documentName") == "Test Contract"
            assert data.get("documentDescription") == "A test contract"
            assert data.get("senderName") == "Sales Team"
            assert data.get("senderEmail") == "sales@company.com"

    @pytest.mark.asyncio
    async def test_conditional_field_metadata_serializes(self):
        """Should serialize conditional (IF/THEN) field metadata into the fields request part"""
        mock_response = {
            "success": True,
            "documentId": "doc-conditional",
            "status": "review_ready",
            "message": "Document prepared for review"
        }

        conditional_fields = [
            # Controlling checkbox carries metadata.fieldKey
            {
                "type": "checkbox",
                "recipientEmail": "john@example.com",
                "metadata": {"fieldKey": "request_changes"}
            },
            # Dependent field references it
            {
                "type": "text",
                "recipientEmail": "john@example.com",
                "metadata": {
                    "conditional": {
                        "controllingFieldKey": "request_changes",
                        "operator": "is_checked",
                        "action": "show"
                    }
                }
            }
        ]

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            await TurboSign.create_signature_review_link(
                file_link="https://example.com/doc.pdf",
                recipients=self.mock_recipients(),
                fields=conditional_fields
            )

            # fields is json.dumps'd wholesale into the request body — metadata must ride along.
            data = mock_client.post.call_args[1]["data"]
            sent_fields = json.loads(data["fields"])
            assert sent_fields[0]["metadata"] == {"fieldKey": "request_changes"}
            assert sent_fields[1]["metadata"]["conditional"] == {
                "controllingFieldKey": "request_changes",
                "operator": "is_checked",
                "action": "show"
            }


    @pytest.mark.asyncio
    async def test_optional_field_sends_required_false(self):
        """Should send required:false for an optional field and omit required when unset"""
        mock_response = {
            "success": True,
            "documentId": "doc-optional",
            "status": "review_ready",
            "message": "Document prepared for review"
        }

        fields = [
            {"type": "signature", "recipientEmail": "john@example.com", "page": 1, "x": 100, "y": 500, "width": 200, "height": 50, "required": True},
            {"type": "text", "recipientEmail": "john@example.com", "page": 1, "x": 100, "y": 600, "width": 200, "height": 30, "required": False},
            {"type": "date", "recipientEmail": "john@example.com", "page": 1, "x": 100, "y": 650, "width": 120, "height": 30},
        ]

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            await TurboSign.create_signature_review_link(
                file_link="https://example.com/doc.pdf",
                recipients=self.mock_recipients(),
                fields=fields
            )

            data = mock_client.post.call_args[1]["data"]
            sent_fields = json.loads(data["fields"])
            assert sent_fields[0]["required"] is True
            assert sent_fields[1]["required"] is False
            assert "required" not in sent_fields[2]

class TestSendSignature:
    """Test send_signature operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        """Reset client before each test"""
        TurboSign._client = None

    def mock_recipients(self):
        return [{"name": "John Doe", "email": "john@example.com", "signingOrder": 1}]

    def mock_fields(self):
        return [{
            "type": "signature",
            "page": 1,
            "x": 100,
            "y": 500,
            "width": 200,
            "height": 50,
            "recipientEmail": "john@example.com"
        }]

    @pytest.mark.asyncio
    async def test_send_signature_with_emails(self):
        """Should prepare document for signing and send emails"""
        mock_response = {
            "success": True,
            "documentId": "doc-123",
            "status": "UNDER_REVIEW",
            "recipients": [
                {"id": "r-1", "name": "John Doe", "email": "john@example.com", "metadata": {}}
            ],
            "message": "Document sent for signing"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.send_signature(
                file_link="https://storage.example.com/contract.pdf",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["success"] is True
            assert result["documentId"] == "doc-123"
            assert result["status"] == "UNDER_REVIEW"
            assert len(result["recipients"]) == 1
            assert result["recipients"][0]["email"] == "john@example.com"
            mock_client.post.assert_called_once()
            call_args = mock_client.post.call_args
            assert "/turbosign/single/prepare-for-signing" in call_args[0][0]

    @pytest.mark.asyncio
    async def test_handle_file_upload_for_signing(self):
        """Should handle file upload for signing"""
        mock_response = {
            "success": True,
            "documentId": "doc-upload",
            "status": "UNDER_REVIEW",
            "recipients": [
                {"id": "r-1", "name": "John Doe", "email": "john@example.com", "metadata": {}}
            ],
            "message": "Document sent for signing"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.upload_file = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.send_signature(
                file=b"mock-pdf-content",
                file_name="contract.pdf",
                recipients=self.mock_recipients(),
                fields=self.mock_fields()
            )

            assert result["documentId"] == "doc-upload"
            assert result["status"] == "UNDER_REVIEW"


class TestGetStatus:
    """Test get_status operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_get_document_status(self):
        """Should get document status"""
        mock_response = {
            "status": "pending"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_status("doc-123")

            assert result["status"] == "pending"
            mock_client.get.assert_called_once_with("/turbosign/documents/doc-123/status")


class TestGetRecipients:
    """Test get_recipients operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    def mock_response(self):
        """The wire shape after the HTTP client unwraps {data: ...}"""
        return {
            "document": {
                "id": "doc-123",
                "name": "Mutual NDA",
                "status": "under_review",
                "createdOn": "2026-01-01T00:00:00.000Z",
                "sentOn": "2026-01-02T08:59:00.000Z",
                "expiresAt": None,
                "sentBy": {"name": "Jane Sender", "email": "jane@acme.com"},
            },
            "recipients": [
                {
                    "id": "rec-1",
                    "name": "John Signer",
                    "email": "john@example.com",
                    "status": "completed",
                    "effectiveStatus": "completed",
                    "signedOn": "2026-02-01T10:00:00.000Z",
                    "signingOrder": 1,
                    "delivery": {
                        "firstSentOn": "2026-01-02T09:00:00.000Z",
                        "lastSentOn": "2026-01-09T09:00:00.000Z",
                        "totalSent": 3,
                        "reminderCount": 1,
                        "lastRemindedAt": "2026-01-09T09:00:00.000Z",
                        "warningCount": 0,
                        "lastWarningAt": None,
                    },
                },
                {
                    "id": "rec-2",
                    "name": "Ada Signer",
                    "email": "ada@example.com",
                    "status": "pending",
                    "effectiveStatus": "pending",
                    "signedOn": None,
                    "signingOrder": 2,
                    "delivery": {
                        "firstSentOn": "2026-01-02T09:00:00.000Z",
                        "lastSentOn": "2026-01-02T09:00:00.000Z",
                        "totalSent": 1,
                        "reminderCount": 0,
                        # Stamped by the initial send — NOT evidence of a reminder.
                        "lastRemindedAt": "2026-01-02T09:00:00.000Z",
                        "warningCount": 0,
                        "lastWarningAt": None,
                    },
                },
            ],
            "summary": {
                "total": 2, "pending": 1, "viewed": 0, "completed": 1,
                "voided": 0, "expired": 0, "waitingOn": 1,
            },
        }

    def voided_response(self):
        """A voided document: the unsigned signer is stranded, the signed one is not."""
        payload = self.mock_response()
        payload["document"]["status"] = "voided"
        payload["recipients"][1]["effectiveStatus"] = "voided"
        payload["summary"] = {
            "total": 2, "pending": 0, "viewed": 0, "completed": 1,
            "voided": 1, "expired": 0, "waitingOn": 0,
        }
        return payload

    @pytest.mark.asyncio
    async def test_reports_email_history_per_recipient(self):
        """Should report when each recipient was emailed and how many times"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=self.mock_response())
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_recipients("doc-123")

            chased = result["recipients"][0]["delivery"]
            assert chased["totalSent"] == 3
            assert chased["firstSentOn"] == "2026-01-02T09:00:00.000Z"
            assert chased["lastSentOn"] == "2026-01-09T09:00:00.000Z"
            assert chased["reminderCount"] == 1
            # Emailed once and never reminded: reminderCount stays 0, but lastRemindedAt
            # is NOT None — the initial send stamps it as the reminder cadence clock.
            once = result["recipients"][1]["delivery"]
            assert once["totalSent"] == 1
            assert once["reminderCount"] == 0
            assert once["lastRemindedAt"] == once["firstSentOn"]
            assert result["document"]["sentOn"] == "2026-01-02T08:59:00.000Z"

    @pytest.mark.asyncio
    async def test_surfaces_voided_effective_status_without_revoking_a_signature(self):
        """Should strand unsigned recipients on a voided document but keep completed ones"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=self.voided_response())
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_recipients("doc-123")

            # Someone who signed still signed — voiding the document does not undo it
            assert result["recipients"][0]["effectiveStatus"] == "completed"
            # The unsigned signer is stranded, though the raw DB status is still "pending"
            assert result["recipients"][1]["status"] == "pending"
            assert result["recipients"][1]["effectiveStatus"] == "voided"
            assert result["summary"]["voided"] == 1
            assert result["summary"]["waitingOn"] == 0

    @pytest.mark.asyncio
    async def test_get_every_recipient_with_status(self):
        """Should get every recipient with their signing status"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=self.mock_response())
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_recipients("doc-123")

            assert len(result["recipients"]) == 2
            assert result["recipients"][0]["status"] == "completed"
            assert result["recipients"][0]["effectiveStatus"] == "completed"
            assert result["recipients"][0]["email"] == "john@example.com"
            assert result["recipients"][0]["signedOn"] == "2026-02-01T10:00:00.000Z"
            assert result["recipients"][0]["signingOrder"] == 1
            # A pending signer has no signedOn timestamp
            assert result["recipients"][1]["status"] == "pending"
            assert result["recipients"][1]["signedOn"] is None
            mock_client.get.assert_called_once_with("/turbosign/documents/doc-123/recipients")

    @pytest.mark.asyncio
    async def test_reports_sender_and_summary(self):
        """Should expose who sent the document and the pending/completed roll-up"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=self.mock_response())
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_recipients("doc-123")

            assert result["document"]["sentBy"] == {"name": "Jane Sender", "email": "jane@acme.com"}
            # Document status distinguishes a voided/expired doc from one still waiting
            assert result["document"]["status"] == "under_review"
            assert result["summary"] == {
                "total": 2, "pending": 1, "viewed": 0, "completed": 1,
                "voided": 0, "expired": 0, "waitingOn": 1,
            }

    @pytest.mark.asyncio
    async def test_raises_not_found_for_unknown_document(self):
        """Should propagate NotFoundError for an unknown document"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(side_effect=NotFoundError("Document not found"))
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            with pytest.raises(NotFoundError):
                await TurboSign.get_recipients("missing-doc")


class TestDownload:
    """Test download operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_download_signed_document(self):
        """Should download signed document via presigned URL"""
        mock_api_response = {
            "downloadUrl": "https://s3.amazonaws.com/bucket/signed-doc.pdf?presigned=token",
            "fileName": "signed-document.pdf"
        }
        mock_pdf_content = b"%PDF-mock-content"

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_api_response)
            mock_get_client.return_value = mock_client

            with patch('httpx.AsyncClient') as mock_httpx:
                mock_http_client = AsyncMock()
                mock_response = MagicMock()
                mock_response.is_success = True
                mock_response.content = mock_pdf_content
                mock_http_client.get = AsyncMock(return_value=mock_response)
                mock_httpx.return_value.__aenter__.return_value = mock_http_client

                TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
                result = await TurboSign.download("doc-123")

                assert result == mock_pdf_content
                mock_client.get.assert_called_once_with("/turbosign/documents/doc-123/download")
                mock_http_client.get.assert_called_once_with(mock_api_response["downloadUrl"])


class TestVoid:
    """Test void operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_void_document_with_reason(self):
        """Should void a document with reason"""
        mock_response = {
            "id": "doc-123",
            "name": "Test Document",
            "status": "voided",
            "voidReason": "Document needs revision",
            "voidedAt": "2026-01-26T12:00:00.000Z"
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.void_document("doc-123", "Document needs revision")

            assert result["id"] == "doc-123"
            assert result["name"] == "Test Document"
            assert result["status"] == "voided"
            assert result["voidReason"] == "Document needs revision"
            assert result["voidedAt"] == "2026-01-26T12:00:00.000Z"
            mock_client.post.assert_called_once_with(
                "/turbosign/documents/doc-123/void",
                data={"reason": "Document needs revision"}
            )


class TestChangeRecipientEmail:
    """Fix signer email: the old link is revoked and a fresh request goes out when it is their turn"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_patches_the_new_address_and_returns_whether_it_was_resent(self):
        mock_response = {
            "recipientId": "rec-1",
            "email": "dana@example.com",
            "resent": True,
            "notResentReason": None,
        }
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.patch = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.change_recipient_email("doc-123", "rec-1", "dana@example.com")

            assert result == mock_response
            mock_client.patch.assert_called_once_with(
                "/turbosign/documents/doc-123/recipients/rec-1/email",
                data={"email": "dana@example.com"}
            )

    @pytest.mark.asyncio
    async def test_reports_why_nothing_was_resent(self):
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.patch = AsyncMock(return_value={
                "recipientId": "rec-2", "email": "lee@example.com", "resent": False, "notResentReason": "not_their_turn",
            })
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.change_recipient_email("doc-123", "rec-2", "lee@example.com")

            assert result["resent"] is False
            assert result["notResentReason"] == "not_their_turn"


class TestResend:
    """Test resend operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_resend_email_to_specific_recipients(self):
        """Should resend email to specific recipients"""
        mock_response = {
            "success": True,
            "recipientCount": 2
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.resend_email("doc-123", ["rec-1", "rec-2"])

            assert result["success"] is True
            assert result["recipientCount"] == 2
            mock_client.post.assert_called_once_with(
                "/turbosign/documents/doc-123/resend-email",
                data={"recipientIds": ["rec-1", "rec-2"]}
            )


class TestGetAuditTrail:
    """Test get_audit_trail operation"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_get_audit_trail(self):
        """Should get audit trail for document"""
        mock_response = {
            "document": {
                "id": "doc-123",
                "name": "Test Document"
            },
            "auditTrail": [
                {
                    "id": "audit-1",
                    "documentId": "doc-123",
                    "actionType": "document_created",
                    "timestamp": "2024-01-01T00:00:00Z"
                },
                {
                    "id": "audit-2",
                    "documentId": "doc-123",
                    "actionType": "email_sent",
                    "timestamp": "2024-01-01T00:01:00Z"
                }
            ]
        }

        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(return_value=mock_response)
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            result = await TurboSign.get_audit_trail("doc-123")

            assert result["document"]["id"] == "doc-123"
            assert result["document"]["name"] == "Test Document"
            assert len(result["auditTrail"]) == 2
            assert result["auditTrail"][0]["actionType"] == "document_created"
            mock_client.get.assert_called_once_with("/turbosign/documents/doc-123/audit-trail")


class TestErrorHandling:
    """Test error handling"""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    async def test_throw_error_when_not_configured(self):
        """Should throw error when not configured"""
        with pytest.raises(RuntimeError, match="not configured"):
            await TurboSign.get_status("doc-123")

    @pytest.mark.asyncio
    async def test_handle_not_found_error(self):
        """Should handle not found errors"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.get = AsyncMock(side_effect=NotFoundError("Document not found"))
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            with pytest.raises(NotFoundError, match="Document not found"):
                await TurboSign.get_status("invalid-doc")

    @pytest.mark.asyncio
    async def test_handle_validation_error(self):
        """Should handle validation errors"""
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.post = AsyncMock(side_effect=ValidationError("Invalid email format"))
            mock_get_client.return_value = mock_client

            TurboSign.configure(api_key="test-key", org_id="test-org", sender_email="test@example.com")
            with pytest.raises(ValidationError, match="Invalid email"):
                await TurboSign.send_signature(
                    file_link="https://example.com/doc.pdf",
                    recipients=[{"name": "Test", "email": "invalid-email", "signingOrder": 1}],
                    fields=[]
                )


class TestFileNameFormField:
    """fileName travels as a form field (the API stores it as the document's file name); the
    uploaded part keeps document.<ext>, because the API checks that extension."""

    @pytest.fixture(autouse=True)
    def setup(self):
        TurboSign._client = None

    @pytest.mark.asyncio
    @pytest.mark.parametrize("method", ["send_signature", "create_signature_review_link"])
    async def test_file_name_is_sent_as_form_field(self, method):
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.upload_file = AsyncMock(return_value={"success": True, "documentId": "doc-1"})
            mock_client.sender_email = "test@example.com"
            mock_client.sender_name = None
            mock_get_client.return_value = mock_client

            await getattr(TurboSign, method)(
                file=b"%PDF-1.4 fake",
                file_name="Lease Agreement 2026",
                recipients=[{"name": "John Doe", "email": "john@example.com", "signingOrder": 1}],
                fields=[{"type": "signature", "page": 1, "x": 100, "y": 500, "width": 200, "height": 50, "recipientEmail": "john@example.com"}],
            )

            kwargs = mock_client.upload_file.call_args.kwargs
            assert kwargs["additional_data"]["fileName"] == "Lease Agreement 2026"
            assert kwargs.get("file_name") is None  # part name falls back to document.<ext>

    @pytest.mark.asyncio
    @pytest.mark.parametrize("file_name", [None, ""])
    async def test_no_file_name_sends_no_field(self, file_name):
        with patch.object(TurboSign, '_get_client') as mock_get_client:
            mock_client = MagicMock()
            mock_client.upload_file = AsyncMock(return_value={"success": True, "documentId": "doc-1"})
            mock_client.sender_email = "test@example.com"
            mock_client.sender_name = None
            mock_get_client.return_value = mock_client

            await TurboSign.send_signature(
                file=b"%PDF-1.4 fake",
                file_name=file_name,
                recipients=[{"name": "John Doe", "email": "john@example.com", "signingOrder": 1}],
                fields=[{"type": "signature", "page": 1, "x": 100, "y": 500, "width": 200, "height": 50, "recipientEmail": "john@example.com"}],
            )

            assert "fileName" not in mock_client.upload_file.call_args.kwargs["additional_data"]
