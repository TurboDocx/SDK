package com.turbodocx;

import com.google.gson.Gson;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.turbodocx.models.quote.Quote;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import okhttp3.mockwebserver.RecordedRequest;
import org.junit.jupiter.api.*;

import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/**
 * TurboQuote#acceptQuote ("Mark as accepted") and the late-signature fields. Mirrors the
 * js-sdk turboquote-accept suite case-for-case, per the cross-SDK test-parity rule.
 */
class TurboQuoteAcceptTest {

    private MockWebServer server;
    private TurboQuote quote;
    private final Gson gson = new Gson();

    @BeforeEach
    void setUp() throws IOException {
        server = new MockWebServer();
        server.start();
        quote = new TurboQuoteClient.Builder()
                .apiKey("test-api-key")
                .orgId("test-org-id")
                .baseUrl(server.url("/").toString())
                .build()
                .turboQuote();
    }

    @AfterEach
    void tearDown() throws IOException {
        server.shutdown();
    }

    private void error(int status, String message, String code) {
        Map<String, Object> inner = new LinkedHashMap<>();
        inner.put("message", message);
        inner.put("code", code);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("message", message);
        body.put("error", inner);
        body.put("data", new LinkedHashMap<>());
        server.enqueue(new MockResponse().setResponseCode(status)
                .addHeader("Content-Type", "application/json").setBody(gson.toJson(body)));
    }

    @Test
    void postsEmptyBodyAndUnwrapsQuoteWithAcceptanceFields() throws Exception {
        String result = "{\"id\":\"q-1\",\"status\":\"accepted\",\"signatureStatus\":\"completed\","
                + "\"signatureCompletedAt\":\"2026-12-01T10:00:00.000Z\",\"acceptedAt\":\"2026-12-01T10:00:00.000Z\","
                + "\"acceptedAfterExpiry\":true,\"acceptedBy\":\"u-1\"}";
        server.enqueue(new MockResponse().addHeader("Content-Type", "application/json")
                .setBody("{\"data\":{\"result\":" + result + ",\"message\":\"Quote marked as accepted\"}}"));

        Quote accepted = quote.acceptQuote("q-1");

        RecordedRequest request = server.takeRequest();
        assertEquals("POST", request.getMethod());
        assertEquals("/v1/quotes/q-1/accept", request.getPath());
        JsonObject body = JsonParser.parseString(request.getBody().readUtf8()).getAsJsonObject();
        assertEquals(0, body.size());
        assertEquals("accepted", accepted.getStatus());
        assertEquals("completed", accepted.getSignatureStatus());
        assertEquals("2026-12-01T10:00:00.000Z", accepted.getSignatureCompletedAt());
        assertEquals("2026-12-01T10:00:00.000Z", accepted.getAcceptedAt());
        assertTrue(accepted.getAcceptedAfterExpiry());
        assertEquals("u-1", accepted.getAcceptedBy());
        assertNull(accepted.getSignatureExpiresAt());
    }

    @Test
    void alreadyAcceptedIsATypedConflict() {
        error(409, "This quote is already accepted.", "QUOTE_ALREADY_ACCEPTED");

        TurboDocxException.QuoteAlreadyAcceptedException e = assertThrows(
                TurboDocxException.QuoteAlreadyAcceptedException.class, () -> quote.acceptQuote("q-1"));

        assertTrue(e instanceof TurboDocxException.ConflictException);
        assertEquals("QUOTE_ALREADY_ACCEPTED", e.getCode());
        assertEquals(409, e.getStatusCode());
    }

    @Test
    void notSignedIsATypedValidationException() {
        error(400, "not signed", "QUOTE_NOT_SIGNED");

        TurboDocxException.QuoteNotSignedException e = assertThrows(
                TurboDocxException.QuoteNotSignedException.class, () -> quote.acceptQuote("q-1"));

        assertTrue(e instanceof TurboDocxException.ValidationException);
        assertEquals(400, e.getStatusCode());
    }

    @Test
    void otherErrorsPassThroughUnchanged() {
        error(404, "Quote not found", "QUOTE_NOT_FOUND");
        assertThrows(TurboDocxException.NotFoundException.class, () -> quote.acceptQuote("q-1"));

        error(400, "nope", "CANNOT_ACCEPT_QUOTE");
        TurboDocxException.ValidationException e = assertThrows(
                TurboDocxException.ValidationException.class, () -> quote.acceptQuote("q-1"));
        assertFalse(e instanceof TurboDocxException.QuoteNotSignedException);
        assertEquals("CANNOT_ACCEPT_QUOTE", e.getCode());
    }
}
