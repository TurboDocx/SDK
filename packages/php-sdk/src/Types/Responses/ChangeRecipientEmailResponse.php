<?php

declare(strict_types=1);

namespace TurboDocx\Types\Responses;

/**
 * Response from changeRecipientEmail (Fix signer email)
 */
final class ChangeRecipientEmailResponse
{
    /**
     * @param string $recipientId The signer
     * @param string $email The address now on the signer (trimmed, lower case)
     * @param bool $resent True when a new signing request went to the new address
     * @param string|null $notResentReason "not_their_turn", "single_use_link" or "send_failed"; null when resent
     */
    public function __construct(
        public string $recipientId,
        public string $email,
        public bool $resent,
        public ?string $notResentReason,
    ) {}

    /**
     * Create from array
     *
     * @param array<string, mixed> $data
     * @return self
     */
    public static function fromArray(array $data): self
    {
        return new self(
            recipientId: (string) ($data['recipientId'] ?? ''),
            email: (string) ($data['email'] ?? ''),
            resent: (bool) ($data['resent'] ?? false),
            notResentReason: isset($data['notResentReason']) ? (string) $data['notResentReason'] : null,
        );
    }
}
