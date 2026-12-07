<?php

declare(strict_types=1);

namespace TurboDocx\Exceptions;

/**
 * Thrown by TurboQuote::acceptQuote when the quote's signature is not complete
 * (HTTP 400, QUOTE_NOT_SIGNED).
 */
class QuoteNotSignedException extends ValidationException
{
    public function __construct(string $message = "This quote can't be marked as accepted until its signature is complete.", ?\Throwable $previous = null)
    {
        parent::__construct($message, 'QUOTE_NOT_SIGNED', $previous);
    }
}
