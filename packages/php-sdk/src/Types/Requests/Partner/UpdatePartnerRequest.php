<?php

declare(strict_types=1);

namespace TurboDocx\Types\Requests\Partner;

/**
 * Request for updating the partner's own profile
 */
final class UpdatePartnerRequest
{
    /**
     * @param string|null $displayName Customer-facing display name; null or "" clears it (API validates, max 100 chars)
     */
    public function __construct(
        public readonly ?string $displayName,
    ) {}

    /**
     * Always emit the displayName key so null clears the value.
     *
     * @return array<string, string|null>
     */
    public function toArray(): array
    {
        return ['displayName' => $this->displayName];
    }
}
