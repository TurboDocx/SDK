package com.turbodocx.models;

import com.google.gson.annotations.SerializedName;

/**
 * The partner's own profile.
 *
 * <p>{@code displayName} is the customer-facing name shown to organizations the
 * partner manages. It may be null when no display name is set.</p>
 */
public class PartnerProfile {
    @SerializedName("id")
    private String id;

    @SerializedName("name")
    private String name;

    @SerializedName("displayName")
    private String displayName;

    public String getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public String getDisplayName() {
        return displayName;
    }
}
