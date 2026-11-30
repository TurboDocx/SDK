package com.turbodocx.models;

import com.google.gson.annotations.SerializedName;

/**
 * Response from changeRecipientEmail (Fix signer email)
 */
public class ChangeRecipientEmailResponse {
    @SerializedName("recipientId")
    private String recipientId;

    @SerializedName("email")
    private String email;

    @SerializedName("resent")
    private Boolean resent;

    @SerializedName("notResentReason")
    private String notResentReason;

    public String getRecipientId() {
        return recipientId;
    }

    /** The address now on the signer (trimmed, lower case). */
    public String getEmail() {
        return email;
    }

    /** True when a new signing request went to the new address. */
    public Boolean getResent() {
        return resent;
    }

    /** "not_their_turn", "single_use_link" or "send_failed"; null when it was resent. */
    public String getNotResentReason() {
        return notResentReason;
    }
}
