package com.turbodocx;

import com.google.gson.Gson;
import com.google.gson.JsonArray;
import com.google.gson.JsonParser;
import com.turbodocx.models.*;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import okhttp3.mockwebserver.RecordedRequest;
import org.junit.jupiter.api.*;

import java.io.IOException;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * TurboSign Module Tests
 *
 * Tests for 100% parity with n8n-nodes-turbodocx operations:
 * - createSignatureReviewLink
 * - sendSignature
 * - getStatus
 * - download
 * - voidDocument
 * - resendEmail
 */
class TurboSignTest {

    private MockWebServer server;
    private TurboDocxClient client;
    private final Gson gson = new Gson();

    @BeforeEach
    void setUp() throws IOException {
        server = new MockWebServer();
        server.start();

        client = new TurboDocxClient.Builder()
                .apiKey("test-api-key")
                .orgId("test-org-id")
                .baseUrl(server.url("/").toString())
                .senderEmail("test@example.com")
                .build();
    }

    @AfterEach
    void tearDown() throws IOException {
        server.shutdown();
    }

    // ============================================
    // Configure Tests (4)
    // ============================================

    @Test
    @DisplayName("should configure the client with API key and orgId")
    void configureWithApiKeyAndOrgId() {
        TurboDocxClient testClient = new TurboDocxClient.Builder()
                .apiKey("test-api-key")
                .orgId("test-org-id")
                .senderEmail("test@example.com")
                .build();
        assertNotNull(testClient);
        assertNotNull(testClient.turboSign());
    }

    @Test
    @DisplayName("should configure with custom base URL")
    void configureWithCustomBaseUrl() {
        TurboDocxClient testClient = new TurboDocxClient.Builder()
                .apiKey("test-api-key")
                .orgId("test-org-id")
                .senderEmail("test@example.com")
                .baseUrl("https://custom-api.example.com")
                .build();
        assertNotNull(testClient);
    }

    @Test
    @DisplayName("should throw error when orgId is not configured")
    void errorWhenNoOrgId() {
        assertThrows(TurboDocxException.AuthenticationException.class, () -> {
            new TurboDocxClient.Builder()
                    .apiKey("test-api-key")
                    .build();
        });
    }

    // ============================================
    // PrepareForReview Tests (5)
    // ============================================

    @Test
    @DisplayName("should prepare document for review with file upload")
    void createSignatureReviewLinkWithFileUpload() throws Exception {
        Map<String, Object> responseData = new HashMap<>();
        responseData.put("success", true);
        responseData.put("documentId", "doc-123");
        responseData.put("status", "review_ready");
        responseData.put("previewUrl", "https://preview.example.com/doc-123");
        responseData.put("message", "Document prepared for review");

        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(responseData)));

        CreateSignatureReviewLinkRequest request = new CreateSignatureReviewLinkRequest.Builder()
                .file(new byte[]{0x25, 0x50, 0x44, 0x46}) // %PDF
                .fileName("contract.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(request);

        assertEquals("doc-123", result.getDocumentId());
        assertEquals("review_ready", result.getStatus());
        assertNotNull(result.getPreviewUrl());
        assertTrue(result.isSuccess());

        RecordedRequest recorded = server.takeRequest();
        assertTrue(recorded.getHeader("Content-Type").contains("multipart/form-data"));
    }

    @Test
    @DisplayName("fileName travels as a form field; the uploaded part keeps document.<ext>, even for a name without an extension")
    void fileNameIsSentAsFormField() throws Exception {
        Map<String, Object> responseData = new HashMap<>();
        responseData.put("success", true);
        responseData.put("documentId", "doc-123");
        responseData.put("status", "under_review");
        for (int i = 0; i < 2; i++) {
            server.enqueue(new MockResponse().setResponseCode(200)
                    .setHeader("Content-Type", "application/json").setBody(gson.toJson(responseData)));
        }

        client.turboSign().sendSignature(new SendSignatureRequest.Builder()
                .file(new byte[]{0x25, 0x50, 0x44, 0x46})
                .fileName("Lease Agreement 2026")
                .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build());
        String sendBody = server.takeRequest().getBody().readUtf8();
        assertTrue(sendBody.matches("(?s).*name=\"fileName\".*?\r\n\r\nLease Agreement 2026\r\n.*"), sendBody);
        assertTrue(sendBody.contains("filename=\"document.pdf\""), sendBody);

        client.turboSign().createSignatureReviewLink(new CreateSignatureReviewLinkRequest.Builder()
                .file(new byte[]{0x25, 0x50, 0x44, 0x46})
                .fileName("Review-Copy.pdf")
                .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build());
        String reviewBody = server.takeRequest().getBody().readUtf8();
        assertTrue(reviewBody.matches("(?s).*name=\"fileName\".*?\r\n\r\nReview-Copy.pdf\r\n.*"), reviewBody);
        assertTrue(reviewBody.contains("filename=\"document.pdf\""), reviewBody);

        server.enqueue(new MockResponse().setResponseCode(200)
                .setHeader("Content-Type", "application/json").setBody(gson.toJson(responseData)));
        client.turboSign().sendSignature(new SendSignatureRequest.Builder()
                .file(new byte[]{0x25, 0x50, 0x44, 0x46})
                .fileName("") // the API rejects an empty fileName, so none is sent
                .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build());
        assertFalse(server.takeRequest().getBody().readUtf8().contains("name=\"fileName\""));
    }

    @Test
    @DisplayName("should prepare document for review with file URL")
    void createSignatureReviewLinkWithFileUrl() throws Exception {
        Map<String, Object> responseData = new HashMap<>();
        responseData.put("success", true);
        responseData.put("documentId", "doc-456");
        responseData.put("status", "review_ready");
        responseData.put("previewUrl", "https://preview.example.com/doc-456");

        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(responseData)));

        CreateSignatureReviewLinkRequest request = new CreateSignatureReviewLinkRequest.Builder()
                .fileLink("https://storage.example.com/contract.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(request);

        assertEquals("doc-456", result.getDocumentId());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("POST", recorded.getMethod());
        assertEquals("/turbosign/single/prepare-for-review", recorded.getPath());
    }

    @Test
    @DisplayName("should prepare document for review with deliverable ID")
    void createSignatureReviewLinkWithDeliverableId() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-789",
                        "status", "review_ready"
                ))));

        CreateSignatureReviewLinkRequest request = new CreateSignatureReviewLinkRequest.Builder()
                .deliverableId("deliverable-abc")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(request);

        assertEquals("doc-789", result.getDocumentId());
    }

    @Test
    @DisplayName("should prepare document for review with template ID")
    void createSignatureReviewLinkWithTemplateId() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-template",
                        "status", "review_ready"
                ))));

        CreateSignatureReviewLinkRequest request = new CreateSignatureReviewLinkRequest.Builder()
                .templateId("template-xyz")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(request);

        assertEquals("doc-template", result.getDocumentId());
    }

    @Test
    @DisplayName("should include optional fields in request")
    void createSignatureReviewLinkWithOptionalFields() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-optional",
                        "status", "review_ready"
                ))));

        CreateSignatureReviewLinkRequest request = new CreateSignatureReviewLinkRequest.Builder()
                .fileLink("https://example.com/doc.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .documentName("Test Contract")
                .documentDescription("A test contract")
                .senderName("Sales Team")
                .senderEmail("sales@company.com")
                .ccEmails(Arrays.asList("admin@company.com", "legal@company.com"))
                .build();

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(request);

        assertEquals("doc-optional", result.getDocumentId());
    }

    // ============================================
    // PrepareForSigningSingle Tests (2)
    // ============================================

    @Test
    @DisplayName("should prepare document for signing and send emails")
    void sendSignatureWithUrl() throws Exception {
        Map<String, Object> recipient = new HashMap<>();
        recipient.put("id", "rec-1");
        recipient.put("name", "John Doe");
        recipient.put("email", "john@example.com");
        recipient.put("status", "pending");
        recipient.put("signUrl", "https://sign.example.com/rec-1");

        Map<String, Object> responseData = new HashMap<>();
        responseData.put("success", true);
        responseData.put("documentId", "doc-123");
        responseData.put("status", "sent");
        responseData.put("message", "Document sent for signing");
        responseData.put("recipients", Collections.singletonList(recipient));

        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(responseData)));

        SendSignatureRequest request = new SendSignatureRequest.Builder()
                .fileLink("https://storage.example.com/contract.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        SendSignatureResponse result = client.turboSign().sendSignature(request);

        assertEquals("doc-123", result.getDocumentId());
        assertEquals("sent", result.getStatus());
        assertNotNull(result.getRecipients());
        assertEquals(1, result.getRecipients().size());
        assertNotNull(result.getRecipients().get(0).getSignUrl());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("/turbosign/single/prepare-for-signing", recorded.getPath());
    }

    @Test
    @DisplayName("should handle file upload for signing")
    void sendSignatureWithFileUpload() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-upload",
                        "status", "sent",
                        "recipients", Collections.emptyList()
                ))));

        SendSignatureRequest request = new SendSignatureRequest.Builder()
                .file(new byte[]{0x25, 0x50, 0x44, 0x46})
                .fileName("contract.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(
                        new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build();

        SendSignatureResponse result = client.turboSign().sendSignature(request);

        assertEquals("doc-upload", result.getDocumentId());

        RecordedRequest recorded = server.takeRequest();
        assertTrue(recorded.getHeader("Content-Type").contains("multipart/form-data"));
    }

    // ============================================
    // GetStatus Test (1)
    // ============================================

    @Test
    @DisplayName("should get document status")
    void getStatus() throws Exception {
        Map<String, Object> responseData = new HashMap<>();
        responseData.put("status", "pending");

        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(responseData)));

        DocumentStatusResponse result = client.turboSign().getStatus("doc-123");

        assertEquals("pending", result.getStatus());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("GET", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/status", recorded.getPath());
    }

    // ============================================
    // GetRecipients Tests (3)
    // ============================================

    /** The wire shape the backend returns, envelope included. */
    private static final String RECIPIENTS_BODY = "{\"data\":{"
            + "\"document\":{\"id\":\"doc-123\",\"name\":\"Mutual NDA\",\"status\":\"under_review\","
            + "\"createdOn\":\"2026-01-01T00:00:00.000Z\",\"sentOn\":\"2026-01-02T08:59:00.000Z\","
            + "\"expiresAt\":null,"
            + "\"sentBy\":{\"name\":\"Jane Sender\",\"email\":\"jane@acme.com\"}},"
            + "\"recipients\":["
            + "{\"id\":\"rec-1\",\"name\":\"John Signer\",\"email\":\"john@example.com\","
            + "\"status\":\"completed\",\"effectiveStatus\":\"completed\","
            + "\"signedOn\":\"2026-02-01T10:00:00.000Z\",\"signingOrder\":1,"
            + "\"delivery\":{\"firstSentOn\":\"2026-01-02T09:00:00.000Z\","
            + "\"lastSentOn\":\"2026-01-09T09:00:00.000Z\",\"totalSent\":3,"
            + "\"reminderCount\":1,\"lastRemindedAt\":\"2026-01-09T09:00:00.000Z\","
            + "\"warningCount\":0,\"lastWarningAt\":null}},"
            + "{\"id\":\"rec-2\",\"name\":\"Ada Signer\",\"email\":\"ada@example.com\","
            + "\"status\":\"pending\",\"effectiveStatus\":\"pending\","
            + "\"signedOn\":null,\"signingOrder\":2,"
            + "\"delivery\":{\"firstSentOn\":\"2026-01-02T09:00:00.000Z\","
            + "\"lastSentOn\":\"2026-01-02T09:00:00.000Z\",\"totalSent\":1,"
            + "\"reminderCount\":0,\"lastRemindedAt\":\"2026-01-02T09:00:00.000Z\","
            + "\"warningCount\":0,\"lastWarningAt\":null}}],"
            + "\"summary\":{\"total\":2,\"pending\":1,\"viewed\":0,\"completed\":1,"
            + "\"voided\":0,\"expired\":0,\"waitingOn\":1}}}";

    /** A voided document: the unsigned signer reads voided, the signed one stays completed. */
    private static final String VOIDED_RECIPIENTS_BODY = "{\"data\":{"
            + "\"document\":{\"id\":\"doc-123\",\"name\":\"Mutual NDA\",\"status\":\"voided\","
            + "\"createdOn\":\"2026-01-01T00:00:00.000Z\",\"sentOn\":\"2026-01-02T08:59:00.000Z\","
            + "\"expiresAt\":null,"
            + "\"sentBy\":{\"name\":\"Jane Sender\",\"email\":\"jane@acme.com\"}},"
            + "\"recipients\":["
            + "{\"id\":\"rec-1\",\"name\":\"John Signer\",\"email\":\"john@example.com\","
            + "\"status\":\"completed\",\"effectiveStatus\":\"completed\","
            + "\"signedOn\":\"2026-02-01T10:00:00.000Z\",\"signingOrder\":1,"
            + "\"delivery\":{\"totalSent\":1,\"reminderCount\":0,\"warningCount\":0}},"
            + "{\"id\":\"rec-2\",\"name\":\"Ada Signer\",\"email\":\"ada@example.com\","
            + "\"status\":\"pending\",\"effectiveStatus\":\"voided\","
            + "\"signedOn\":null,\"signingOrder\":2,"
            + "\"delivery\":{\"totalSent\":1,\"reminderCount\":0,\"warningCount\":0}}],"
            + "\"summary\":{\"total\":2,\"pending\":0,\"viewed\":0,\"completed\":1,"
            + "\"voided\":1,\"expired\":0,\"waitingOn\":0}}}";

    @Test
    @DisplayName("should get every recipient with their signing status")
    void getRecipients() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(RECIPIENTS_BODY));

        DocumentRecipientsResponse result = client.turboSign().getRecipients("doc-123");

        assertEquals(2, result.getRecipients().size());
        assertEquals("completed", result.getRecipients().get(0).getStatus());
        assertEquals("completed", result.getRecipients().get(0).getEffectiveStatus());
        assertEquals("john@example.com", result.getRecipients().get(0).getEmail());
        assertEquals("2026-02-01T10:00:00.000Z", result.getRecipients().get(0).getSignedOn());
        assertEquals(1, result.getRecipients().get(0).getSigningOrder());
        // A pending signer has no signedOn timestamp
        assertNull(result.getRecipients().get(1).getSignedOn());
        assertEquals("pending", result.getRecipients().get(1).getStatus());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("GET", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/recipients", recorded.getPath());
    }

    @Test
    @DisplayName("should expose who sent the document and the pending/completed roll-up")
    void getRecipientsSummaryAndSender() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(RECIPIENTS_BODY));

        DocumentRecipientsResponse result = client.turboSign().getRecipients("doc-123");

        assertEquals("Jane Sender", result.getDocument().getSentBy().getName());
        assertEquals("jane@acme.com", result.getDocument().getSentBy().getEmail());
        // Document status is what distinguishes a voided/expired doc from one still waiting
        assertEquals("under_review", result.getDocument().getStatus());
        assertEquals("2026-01-02T08:59:00.000Z", result.getDocument().getSentOn());
        assertEquals(2, result.getSummary().getTotal());
        assertEquals(1, result.getSummary().getPending());
        assertEquals(0, result.getSummary().getViewed());
        assertEquals(1, result.getSummary().getCompleted());
        assertEquals(0, result.getSummary().getVoided());
        assertEquals(0, result.getSummary().getExpired());
        assertEquals(1, result.getSummary().getWaitingOn());
    }

    @Test
    @DisplayName("should report each recipient's email history")
    void getRecipientsDelivery() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(RECIPIENTS_BODY));

        DocumentRecipientsResponse result = client.turboSign().getRecipients("doc-123");

        DocumentRecipientsResponse.RecipientDelivery chased = result.getRecipients().get(0).getDelivery();
        assertEquals(3, chased.getTotalSent());
        assertEquals("2026-01-02T09:00:00.000Z", chased.getFirstSentOn());
        assertEquals("2026-01-09T09:00:00.000Z", chased.getLastSentOn());
        assertEquals(1, chased.getReminderCount());
        assertEquals(0, chased.getWarningCount());

        // Emailed once and never reminded: reminder count stays 0, but lastRemindedAt is
        // NOT null — the initial send stamps it as the reminder cadence clock.
        DocumentRecipientsResponse.RecipientDelivery once = result.getRecipients().get(1).getDelivery();
        assertEquals(1, once.getTotalSent());
        assertEquals(0, once.getReminderCount());
        assertEquals(once.getFirstSentOn(), once.getLastSentOn());
        assertEquals(once.getFirstSentOn(), once.getLastRemindedAt());
    }

    @Test
    @DisplayName("should surface voided as a recipient's effective status without revoking a signature")
    void getRecipientsEffectiveStatusOnVoidedDocument() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(VOIDED_RECIPIENTS_BODY));

        DocumentRecipientsResponse result = client.turboSign().getRecipients("doc-123");

        // Someone who signed still signed — voiding the document does not undo it
        assertEquals("completed", result.getRecipients().get(0).getEffectiveStatus());
        // The unsigned signer is stranded, even though the raw DB status is still "pending"
        assertEquals("pending", result.getRecipients().get(1).getStatus());
        assertEquals("voided", result.getRecipients().get(1).getEffectiveStatus());
        assertEquals(1, result.getSummary().getVoided());
        assertEquals(0, result.getSummary().getWaitingOn());
    }

    @Test
    @DisplayName("should throw NotFoundException for an unknown document")
    void getRecipientsNotFound() {
        server.enqueue(new MockResponse()
                .setResponseCode(404)
                .setHeader("Content-Type", "application/json")
                .setBody("{\"message\":\"Document not found\",\"type\":\"DocumentNotFound\"}"));

        assertThrows(TurboDocxException.NotFoundException.class,
                () -> client.turboSign().getRecipients("missing-doc"));
    }

    // ============================================
    // Void Test (1)
    // ============================================

    @Test
    @DisplayName("should void a document with reason")
    void voidDocument() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "id", "doc-123",
                        "name", "Test Document",
                        "status", "voided",
                        "voidReason", "Document needs revision",
                        "voidedAt", "2026-01-26T12:00:00.000Z"
                ))));

        VoidDocumentResponse result = client.turboSign().voidDocument("doc-123", "Document needs revision");

        assertEquals("doc-123", result.getId());
        assertEquals("Test Document", result.getName());
        assertEquals("voided", result.getStatus());
        assertEquals("Document needs revision", result.getVoidReason());
        assertEquals("2026-01-26T12:00:00.000Z", result.getVoidedAt());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("POST", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/void", recorded.getPath());
    }

    // ============================================
    // Resend Test (1)
    // ============================================

    @Test
    @DisplayName("should resend email to specific recipients")
    void resendEmail() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "recipientCount", 2
                ))));

        ResendEmailResponse result = client.turboSign().resendEmail("doc-123", Arrays.asList("rec-1", "rec-2"));

        assertTrue(result.getSuccess());
        assertEquals(2, result.getRecipientCount());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("POST", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/resend-email", recorded.getPath());
    }

    // ============================================
    // ChangeRecipientEmail Test: Fix signer email revokes the old link and resends when it is their turn
    // ============================================

    @Test
    @DisplayName("should PATCH the new address and say why nothing was resent")
    void changeRecipientEmail() throws Exception {
        Map<String, Object> data = new HashMap<>();
        data.put("recipientId", "rec-1");
        data.put("email", "dana@example.com");
        data.put("resent", false);
        data.put("notResentReason", "not_their_turn");
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of("data", data))));

        ChangeRecipientEmailResponse result =
                client.turboSign().changeRecipientEmail("doc-123", "rec-1", "dana@example.com");

        assertEquals("rec-1", result.getRecipientId());
        assertEquals("dana@example.com", result.getEmail());
        assertFalse(result.getResent());
        assertEquals("not_their_turn", result.getNotResentReason());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("PATCH", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/recipients/rec-1/email", recorded.getPath());
        assertEquals("{\"email\":\"dana@example.com\"}", recorded.getBody().readUtf8());
    }

    // ============================================
    // GetAuditTrail Test (1)
    // ============================================

    @Test
    @DisplayName("should get audit trail for document")
    void getAuditTrail() throws Exception {
        Map<String, Object> entry1 = new HashMap<>();
        entry1.put("id", "audit-1");
        entry1.put("documentId", "doc-123");
        entry1.put("actionType", "document_created");
        entry1.put("timestamp", "2024-01-01T00:00:00Z");

        Map<String, Object> entry2 = new HashMap<>();
        entry2.put("id", "audit-2");
        entry2.put("documentId", "doc-123");
        entry2.put("actionType", "document_signed");
        entry2.put("timestamp", "2024-01-01T12:00:00Z");

        Map<String, Object> document = new HashMap<>();
        document.put("id", "doc-123");
        document.put("name", "Test Document");

        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "document", document,
                        "auditTrail", Arrays.asList(entry1, entry2)
                ))));

        AuditTrailResponse result = client.turboSign().getAuditTrail("doc-123");

        assertEquals("doc-123", result.getDocument().getId());
        assertEquals("Test Document", result.getDocument().getName());
        assertEquals(2, result.getAuditTrail().size());
        assertEquals("document_created", result.getAuditTrail().get(0).getActionType());

        RecordedRequest recorded = server.takeRequest();
        assertEquals("GET", recorded.getMethod());
        assertEquals("/turbosign/documents/doc-123/audit-trail", recorded.getPath());
    }

    // ============================================
    // Error Handling Tests (5)
    // ============================================

    @Test
    @DisplayName("should throw error when API key is not configured")
    void errorWhenNoApiKey() {
        assertThrows(IllegalArgumentException.class, () -> {
            new TurboDocxClient.Builder().orgId("test-org").build();
        });
    }

    @Test
    @DisplayName("should throw NotFoundException for 404 errors")
    void handleNotFoundError() {
        server.enqueue(new MockResponse()
                .setResponseCode(404)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "message", "Document not found",
                        "code", "DOCUMENT_NOT_FOUND"
                ))));

        TurboDocxException.NotFoundException exception = assertThrows(TurboDocxException.NotFoundException.class, () -> {
            client.turboSign().getStatus("invalid-doc");
        });

        assertEquals(404, exception.getStatusCode());
        assertEquals("Document not found", exception.getMessage());
        assertEquals("DOCUMENT_NOT_FOUND", exception.getCode());
    }

    @Test
    @DisplayName("should throw ValidationException for 400 errors")
    void handleValidationError() {
        server.enqueue(new MockResponse()
                .setResponseCode(400)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "message", "Validation failed: Invalid email format",
                        "code", "VALIDATION_ERROR"
                ))));

        SendSignatureRequest request = new SendSignatureRequest.Builder()
                .fileLink("https://example.com/doc.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("Test", "invalid-email", 1)))
                .fields(Collections.emptyList())
                .build();

        TurboDocxException.ValidationException exception = assertThrows(TurboDocxException.ValidationException.class, () -> {
            client.turboSign().sendSignature(request);
        });

        assertEquals(400, exception.getStatusCode());
        assertTrue(exception.getMessage().contains("Validation"));
    }

    @Test
    @DisplayName("should throw AuthenticationException for 401 errors")
    void handleAuthenticationError() {
        server.enqueue(new MockResponse()
                .setResponseCode(401)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "message", "Invalid API key",
                        "code", "UNAUTHORIZED"
                ))));

        TurboDocxException.AuthenticationException exception = assertThrows(TurboDocxException.AuthenticationException.class, () -> {
            client.turboSign().getStatus("doc-123");
        });

        assertEquals(401, exception.getStatusCode());
    }

    @Test
    @DisplayName("should throw RateLimitException for 429 errors")
    void handleRateLimitError() {
        server.enqueue(new MockResponse()
                .setResponseCode(429)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "message", "Rate limit exceeded",
                        "code", "RATE_LIMIT_EXCEEDED"
                ))));

        TurboDocxException.RateLimitException exception = assertThrows(TurboDocxException.RateLimitException.class, () -> {
            client.turboSign().getStatus("doc-123");
        });

        assertEquals(429, exception.getStatusCode());
    }

    @Test
    @DisplayName("should serialize conditional (IF/THEN) field metadata into the fields request part")
    void sendSignatureSerializesConditionalMetadata() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-conditional",
                        "status", "UNDER_REVIEW",
                        "message", "Document sent for signing"
                ))));

        SendSignatureRequest request = new SendSignatureRequest.Builder()
                .fileLink("https://example.com/doc.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Arrays.asList(
                        // Controlling checkbox
                        new Field.Builder()
                                .type("checkbox")
                                .recipientEmail("john@example.com")
                                .metadata(FieldMetadata.forFieldKey("request_changes"))
                                .build(),
                        // Dependent field
                        new Field.Builder()
                                .type("text")
                                .recipientEmail("john@example.com")
                                .metadata(FieldMetadata.forConditional(
                                        new FieldConditional("request_changes", "is_checked", "show")))
                                .build()))
                .build();

        SendSignatureResponse result = client.turboSign().sendSignature(request);
        assertEquals("doc-conditional", result.getDocumentId());

        // fields is JSON-stringified wholesale into the request body — metadata must ride along.
        RecordedRequest recorded = server.takeRequest();
        Map<?, ?> body = gson.fromJson(recorded.getBody().readUtf8(), Map.class);
        String fieldsJson = (String) body.get("fields");
        Field[] sentFields = gson.fromJson(fieldsJson, Field[].class);

        assertNotNull(sentFields[0].getMetadata());
        assertEquals("request_changes", sentFields[0].getMetadata().getFieldKey());
        assertNotNull(sentFields[1].getMetadata());
        FieldConditional conditional = sentFields[1].getMetadata().getConditional();
        assertNotNull(conditional);
        assertEquals("request_changes", conditional.getControllingFieldKey());
        assertEquals("is_checked", conditional.getOperator());
        assertEquals("show", conditional.getAction());
    }

    @Test
    @DisplayName("should send required:false for an optional field and omit required when unset")
    void sendSignatureSerializesOptionalFieldRequired() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-optional",
                        "status", "UNDER_REVIEW",
                        "message", "Document sent for signing"
                ))));

        SendSignatureRequest request = new SendSignatureRequest.Builder()
                .fileLink("https://example.com/doc.pdf")
                .recipients(Collections.singletonList(
                        new Recipient("John Doe", "john@example.com", 1)))
                .fields(Arrays.asList(
                        new Field.Builder().type("signature").recipientEmail("john@example.com")
                                .page(1).x(100).y(500).width(200).height(50).required(true).build(),
                        new Field.Builder().type("text").recipientEmail("john@example.com")
                                .page(1).x(100).y(600).width(200).height(30).required(false).build(),
                        new Field.Builder().type("date").recipientEmail("john@example.com")
                                .page(1).x(100).y(650).width(120).height(30).build()))
                .build();

        client.turboSign().sendSignature(request);

        RecordedRequest recorded = server.takeRequest();
        Map<?, ?> body = gson.fromJson(recorded.getBody().readUtf8(), Map.class);
        // Parse as a JsonArray: deserializing to Field[] cannot tell an absent key from null.
        JsonArray sentFields = JsonParser.parseString((String) body.get("fields")).getAsJsonArray();

        assertTrue(sentFields.get(0).getAsJsonObject().get("required").getAsBoolean());
        assertTrue(sentFields.get(1).getAsJsonObject().has("required"));
        assertFalse(sentFields.get(1).getAsJsonObject().get("required").getAsBoolean());
        assertFalse(sentFields.get(2).getAsJsonObject().has("required"));
    }

    // ---- recipients: always present on a successful send / review-link response (#99) ----

    @Test
    @DisplayName("createSignatureReviewLink returns the recipients the backend sends")
    void reviewLinkReturnsRecipients() throws Exception {
        Map<String, Object> recipient = new HashMap<>();
        recipient.put("id", "rec-1");
        recipient.put("name", "John Doe");
        recipient.put("email", "john@example.com");
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of(
                        "success", true,
                        "documentId", "doc-123",
                        "status", "review_ready",
                        "previewUrl", "https://preview.example.com/doc-123",
                        "recipients", Collections.singletonList(recipient)))));

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(
                new CreateSignatureReviewLinkRequest.Builder()
                        .fileLink("https://storage.example.com/contract.pdf")
                        .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                        .fields(Collections.singletonList(
                                new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                        .build());

        assertEquals("rec-1", result.getRecipients().get(0).getId());
        assertEquals("john@example.com", result.getRecipients().get(0).getEmail());
    }

    @Test
    @DisplayName("sendSignature recipients is an empty list, never null, when the key is absent")
    void sendSignatureRecipientsNeverNull() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of("success", true, "documentId", "doc-123", "status", "sent"))));

        SendSignatureResponse result = client.turboSign().sendSignature(new SendSignatureRequest.Builder()
                .fileLink("https://storage.example.com/contract.pdf")
                .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                .fields(Collections.singletonList(new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                .build());

        assertNotNull(result.getRecipients());
        assertTrue(result.getRecipients().isEmpty());
    }

    @Test
    @DisplayName("createSignatureReviewLink recipients is an empty list, never null, when the key is absent")
    void reviewLinkRecipientsNeverNull() throws Exception {
        server.enqueue(new MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(gson.toJson(Map.of("success", true, "documentId", "doc-123", "status", "review_ready"))));

        CreateSignatureReviewLinkResponse result = client.turboSign().createSignatureReviewLink(
                new CreateSignatureReviewLinkRequest.Builder()
                        .fileLink("https://storage.example.com/contract.pdf")
                        .recipients(Collections.singletonList(new Recipient("John Doe", "john@example.com", 1)))
                        .fields(Collections.singletonList(
                                new Field("signature", 1, 100, 500, 200, 50, "john@example.com")))
                        .build());

        assertNotNull(result.getRecipients());
        assertTrue(result.getRecipients().isEmpty());
    }
}
