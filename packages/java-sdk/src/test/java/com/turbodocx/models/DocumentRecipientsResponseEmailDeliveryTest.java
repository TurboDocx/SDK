package com.turbodocx.models;

import com.google.gson.Gson;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;

/** Each signer's email delivery summary (what happened to their last signing email) is parsed. */
class DocumentRecipientsResponseEmailDeliveryTest {

    @Test
    void parsesEachSignersEmailDeliverySummary() {
        String json = "{\"recipients\":["
                + "{\"id\":\"rec-1\",\"emailDelivery\":{\"status\":\"bounced\",\"at\":\"2026-01-02T09:01:00.000Z\",\"reason\":\"address_not_found\"}},"
                + "{\"id\":\"rec-2\",\"emailDelivery\":{\"status\":null,\"at\":null,\"reason\":null}}"
                + "]}";

        DocumentRecipientsResponse response = new Gson().fromJson(json, DocumentRecipientsResponse.class);

        DocumentRecipientsResponse.EmailDelivery bounced = response.getRecipients().get(0).getEmailDelivery();
        assertEquals("bounced", bounced.getStatus());
        assertEquals("2026-01-02T09:01:00.000Z", bounced.getAt());
        assertEquals("address_not_found", bounced.getReason());
        assertNull(response.getRecipients().get(1).getEmailDelivery().getStatus());
    }
}
