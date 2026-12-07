<?php

declare(strict_types=1);

namespace TurboDocx\Exceptions;

/**
 * Thrown by TurboQuote::acceptQuote when the quote is already accepted
 * (HTTP 409, QUOTE_ALREADY_ACCEPTED).
 */
class QuoteAlreadyAcceptedException extends ConflictException
{
    public function __construct(string $message = 'This quote is already accepted.', ?\Throwable $previous = null)
    {
        parent::__construct($message, 'QUOTE_ALREADY_ACCEPTED', $previous);
    }
}
