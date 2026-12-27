package com.turbodocx;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import okhttp3.mockwebserver.MockResponse;
import okhttp3.mockwebserver.MockWebServer;
import okhttp3.mockwebserver.RecordedRequest;
import org.junit.jupiter.api.*;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import java.io.IOException;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/** Webhook payload versions (legacyFormat) and the event catalog. */
class TurboWebhooksPayloadVersionTest {

    private static final List<String> URLS = List.of("https://example.com/hook");
    private static final List<String> EVENTS = List.of("quote.accepted");

    private MockWebServer server;
    private TurboWebhooks webhooks;

    @BeforeEach
    void setUp() throws IOException {
        server = new MockWebServer();
        server.start();
        webhooks = new TurboDocxClient.Builder()
                .apiKey("TDX-test-key")
                .orgId("test-org-id")
                .baseUrl(server.url("/").toString())
                .buildWebhooksClient();
    }

    @AfterEach
    void tearDown() throws IOException {
        server.shutdown();
    }

    private void respond(String body) {
        server.enqueue(new MockResponse().setHeader("Content-Type", "application/json").setBody(body));
    }

    private JsonObject sentBody() throws InterruptedException {
        return JsonParser.parseString(server.takeRequest().getBody().readUtf8()).getAsJsonObject();
    }

    @Test
    void omitsLegacyFormatWhenUnset() throws Exception {
        for (int i = 0; i < 4; i++) respond("{\"data\":{\"id\":\"wh-1\"},\"message\":\"ok\"}");

        webhooks.createWebhook(URLS, EVENTS);
        webhooks.createWebhook(URLS, EVENTS, null);
        webhooks.updateWebhook(null, null, true);
        webhooks.updateWebhook(null, null, true, null);

        for (int i = 0; i < 4; i++) assertFalse(sentBody().has("legacyFormat"));
    }

    @ParameterizedTest
    @ValueSource(booleans = {false, true})
    void sendsLegacyFormatWhenSet(boolean legacyFormat) throws Exception {
        respond("{\"data\":{\"id\":\"wh-1\"},\"message\":\"ok\"}");
        respond("{\"data\":{\"id\":\"wh-1\"},\"message\":\"ok\"}");

        webhooks.createWebhook(URLS, EVENTS, legacyFormat);
        webhooks.updateWebhook(null, null, null, legacyFormat);

        assertEquals(legacyFormat, sentBody().get("legacyFormat").getAsBoolean());
        JsonObject patch = sentBody();
        assertEquals(1, patch.size());
        assertEquals(legacyFormat, patch.get("legacyFormat").getAsBoolean());
    }

    @Test
    void getWebhookReadsLegacyFormatBack() throws Exception {
        respond("{\"data\":{\"legacyFormat\":false}}");

        assertFalse(webhooks.getWebhook().get("legacyFormat").getAsBoolean());
    }

    @Test
    void listWebhookEventsReturnsProducts() throws Exception {
        respond("{\"data\":{\"products\":[{\"key\":\"turboquote\",\"events\":[{\"name\":\"quote.accepted\"}]}]}}");

        JsonArray products = webhooks.listWebhookEvents();

        RecordedRequest request = server.takeRequest();
        assertEquals("GET", request.getMethod());
        assertEquals("/api/webhooks/events", request.getPath());
        assertEquals("turboquote", products.get(0).getAsJsonObject().get("key").getAsString());
    }
}
