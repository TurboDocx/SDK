<?php

declare(strict_types=1);

namespace TurboDocx\Types\Responses;

/**
 * What happened to a signer's last signing email. Raw provider text never leaves the server.
 */
final class EmailDelivery
{
    /**
     * @param string|null $status null until an outcome comes back, then "sent", "delivered", "delayed",
     *                            "bounced", "blocked", "complained" or "failed" ("sent" only means handed over)
     * @param string|null $at ISO timestamp of that outcome
     * @param string|null $reason A reason key, e.g. "address_not_found", "previously_bounced", "spam_report"
     */
    public function __construct(
        public ?string $status,
        public ?string $at,
        public ?string $reason,
    ) {}

    /**
     * @param array<string, mixed> $data
     */
    public static function fromArray(array $data): self
    {
        return new self(
            status: isset($data['status']) ? (string) $data['status'] : null,
            at: isset($data['at']) ? (string) $data['at'] : null,
            reason: isset($data['reason']) ? (string) $data['reason'] : null,
        );
    }
}
