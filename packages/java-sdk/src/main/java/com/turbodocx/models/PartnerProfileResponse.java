package com.turbodocx.models;

import com.google.gson.annotations.SerializedName;

/**
 * Response wrapper for reading or updating the partner's own profile.
 *
 * <p>Matches the API envelope {@code { success, data }}.</p>
 */
public class PartnerProfileResponse {
    @SerializedName("success")
    private boolean success;

    @SerializedName("data")
    private PartnerProfile data;

    public boolean isSuccess() {
        return success;
    }

    public PartnerProfile getData() {
        return data;
    }
}
