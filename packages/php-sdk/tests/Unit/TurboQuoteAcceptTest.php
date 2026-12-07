<?php

declare(strict_types=1);

namespace TurboDocx\Tests\Unit;

require_once __DIR__ . '/TurboQuoteTest.php';

use PHPUnit\Framework\TestCase;
use TurboDocx\Exceptions\ConflictException;
use TurboDocx\Exceptions\NotFoundException;
use TurboDocx\Exceptions\QuoteAlreadyAcceptedException;
use TurboDocx\Exceptions\QuoteNotSignedException;
use TurboDocx\Exceptions\ValidationException;
use TurboDocx\TurboQuote;

/**
 * TurboQuote::acceptQuote ("Mark as accepted") and the late-signature fields. Mirrors the
 * js-sdk turboquote-accept suite case-for-case, per the cross-SDK test-parity rule.
 */
final class TurboQuoteAcceptTest extends TestCase
{
    private MockHttpClient $mockClient;

    protected function setUp(): void
    {
        parent::setUp();
        $this->mockClient = new MockHttpClient();
        $ref = new \ReflectionClass(TurboQuote::class);
        $ref->getProperty('client')->setValue(null, $this->mockClient);
    }

    public function testPostsEmptyBodyAndUnwrapsQuoteWithAcceptanceFields(): void
    {
        $this->mockClient->setPostReturn(['result' => [
            'id' => 'q-1',
            'status' => 'accepted',
            'signatureStatus' => 'completed',
            'signatureExpiresAt' => null,
            'signatureCompletedAt' => '2026-12-01T10:00:00.000Z',
            'acceptedAt' => '2026-12-01T10:00:00.000Z',
            'acceptedAfterExpiry' => true,
            'acceptedBy' => 'u-1',
        ], 'message' => 'Quote marked as accepted']);

        $quote = TurboQuote::acceptQuote('q-1');

        $this->assertSame('/v1/quotes/q-1/accept', $this->mockClient->lastPostPath);
        $this->assertEquals(new \stdClass(), $this->mockClient->lastPostData);
        $this->assertSame('accepted', $quote->status);
        $this->assertSame('completed', $quote->signatureStatus);
        $this->assertSame('2026-12-01T10:00:00.000Z', $quote->signatureCompletedAt);
        $this->assertTrue($quote->acceptedAfterExpiry);
        $this->assertSame('u-1', $quote->acceptedBy);
        $this->assertSame('2026-12-01T10:00:00.000Z', $quote->acceptedAt);
        $this->assertTrue($quote->toArray()['acceptedAfterExpiry']);
    }

    public function testAlreadyAcceptedIsATypedConflict(): void
    {
        $this->mockClient->setPostException(new ConflictException('already', 'QUOTE_ALREADY_ACCEPTED'));

        try {
            TurboQuote::acceptQuote('q-1');
            $this->fail('expected QuoteAlreadyAcceptedException');
        } catch (QuoteAlreadyAcceptedException $e) {
            $this->assertInstanceOf(ConflictException::class, $e);
            $this->assertSame('QUOTE_ALREADY_ACCEPTED', $e->errorCode);
            $this->assertSame(409, $e->statusCode);
        }
    }

    public function testNotSignedIsATypedValidationException(): void
    {
        $this->mockClient->setPostException(new ValidationException('not signed', 'QUOTE_NOT_SIGNED'));

        try {
            TurboQuote::acceptQuote('q-1');
            $this->fail('expected QuoteNotSignedException');
        } catch (QuoteNotSignedException $e) {
            $this->assertInstanceOf(ValidationException::class, $e);
            $this->assertSame(400, $e->statusCode);
        }
    }

    public function testNotFoundPassesThroughUnchanged(): void
    {
        $this->mockClient->setPostException(new NotFoundException('Quote not found'));

        $this->expectException(NotFoundException::class);
        TurboQuote::acceptQuote('q-1');
    }

    public function testOtherValidationErrorsAreNotRetyped(): void
    {
        $this->mockClient->setPostException(new ValidationException('nope', 'CANNOT_ACCEPT_QUOTE'));

        try {
            TurboQuote::acceptQuote('q-1');
            $this->fail('expected ValidationException');
        } catch (ValidationException $e) {
            $this->assertNotInstanceOf(QuoteNotSignedException::class, $e);
            $this->assertSame('CANNOT_ACCEPT_QUOTE', $e->errorCode);
        }
    }
}
