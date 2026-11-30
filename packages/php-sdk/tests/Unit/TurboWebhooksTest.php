<?php

declare(strict_types=1);

namespace TurboDocx\Tests\Unit;

use GuzzleHttp\Client;
use GuzzleHttp\Handler\MockHandler;
use GuzzleHttp\HandlerStack;
use GuzzleHttp\Psr7\Response;
use PHPUnit\Framework\TestCase;
use ReflectionClass;
use RuntimeException;
use TurboDocx\Config\HttpClientConfig;
use TurboDocx\Exceptions\AuthenticationException;
use TurboDocx\Exceptions\AuthorizationException;
use TurboDocx\Exceptions\ConflictException;
use TurboDocx\Exceptions\TurboDocxException;
use TurboDocx\HttpClient;
use TurboDocx\TurboWebhooks;
use TurboDocx\Types\Enums\WebhookEvent;

use function TurboDocx\Utils\verifyWebhookSignature;

/**
 * Tests for TurboWebhooks module.
 *
 * The PHP SDK convention (per existing tests) is to cover config + types +
 * exceptions rather than full HTTP mocking (Guzzle mock setup is not used
 * elsewhere). These tests cover:
 *   - AuthorizationException hierarchy + status code
 *   - TurboWebhooks::configure() and configureFromCredentials()
 *   - Lazy getClient() env-var fallback (success + missing-env error)
 *   - verifyWebhookSignature() pure-function helper
 *   - The WebhookEvent enum (all 7 wire strings)
 */
final class TurboWebhooksTest extends TestCase
{
    private const ENV_VARS = [
        'TURBODOCX_API_KEY',
        'TURBODOCX_ORG_ID',
        'TURBODOCX_BASE_URL',
    ];

    protected function setUp(): void
    {
        // Reset the static client so each test starts clean.
        $ref = new ReflectionClass(TurboWebhooks::class);
        $prop = $ref->getProperty('client');
        $prop->setAccessible(true);
        $prop->setValue(null, null);

        // Clear env vars
        foreach (self::ENV_VARS as $var) {
            putenv($var);
            unset($_ENV[$var], $_SERVER[$var]);
        }
    }

    protected function tearDown(): void
    {
        $this->setUp();
    }

    // ============================================
    // AuthorizationException
    // ============================================

    public function testAuthorizationExceptionExtendsTurboDocxException(): void
    {
        $e = new AuthorizationException('Forbidden');
        $this->assertInstanceOf(TurboDocxException::class, $e);
        $this->assertSame(403, $e->statusCode);
        $this->assertSame('AUTHORIZATION_ERROR', $e->errorCode);
    }

    public function testAuthorizationExceptionDefaultMessage(): void
    {
        $e = new AuthorizationException();
        $this->assertStringContainsString('Forbidden', $e->getMessage());
    }

    // ============================================
    // configure() / configureFromCredentials()
    // ============================================

    public function testConfigureAcceptsHttpClientConfigWithSkipSenderValidation(): void
    {
        $config = new HttpClientConfig(
            apiKey: 'TDX-test',
            orgId: 'org-1',
            skipSenderValidation: true,
        );
        TurboWebhooks::configure($config);

        // Client is set; calling list() now would attempt a real HTTP call,
        // but we only need to confirm no exception was raised on configure.
        $this->assertTrue(true);
    }

    public function testConfigureFromCredentialsSetsClientWithoutRequiringSenderEmail(): void
    {
        TurboWebhooks::configureFromCredentials(
            apiKey: 'TDX-test',
            orgId: 'org-1',
            baseUrl: 'http://localhost:3000',
        );

        $ref = new ReflectionClass(TurboWebhooks::class);
        $prop = $ref->getProperty('client');
        $prop->setAccessible(true);
        $this->assertNotNull($prop->getValue());
    }

    // ============================================
    // Lazy getClient() env-var fallback
    // ============================================

    public function testGetClientThrowsWhenEnvVarsMissing(): void
    {
        $ref = new ReflectionClass(TurboWebhooks::class);
        $method = $ref->getMethod('getClient');
        $method->setAccessible(true);

        $this->expectException(RuntimeException::class);
        $this->expectExceptionMessage('TurboWebhooks not configured');

        $method->invoke(null);
    }

    public function testGetClientAutoConfiguresFromEnvVars(): void
    {
        putenv('TURBODOCX_API_KEY=TDX-env-key');
        putenv('TURBODOCX_ORG_ID=env-org-id');

        $ref = new ReflectionClass(TurboWebhooks::class);
        $method = $ref->getMethod('getClient');
        $method->setAccessible(true);

        $client = $method->invoke(null);

        $this->assertNotNull($client);
    }

    // ============================================
    // 409 ConflictException on createWebhook / updateWebhook
    // ============================================

    private function installMockClient(int $status, string $body): void
    {
        $config = new HttpClientConfig(
            apiKey: 'TDX-test',
            orgId: 'org-1',
            skipSenderValidation: true,
        );
        $http = new HttpClient($config);

        $mock = new MockHandler([new Response($status, [], $body)]);
        $stack = HandlerStack::create($mock);
        $guzzle = new Client(['handler' => $stack, 'base_uri' => 'http://localhost/']);

        $httpRef = new ReflectionClass($http);
        $guzzleProp = $httpRef->getProperty('client');
        $guzzleProp->setAccessible(true);
        $guzzleProp->setValue($http, $guzzle);

        $whRef = new ReflectionClass(TurboWebhooks::class);
        $clientProp = $whRef->getProperty('client');
        $clientProp->setAccessible(true);
        $clientProp->setValue(null, $http);
    }

    public function testCreateWebhookThrowsConflictExceptionOn409(): void
    {
        $this->installMockClient(409, '{"message":"Webhook name already in use"}');

        $this->expectException(ConflictException::class);
        $this->expectExceptionMessage('Webhook name already in use');

        TurboWebhooks::createWebhook(
            urls: ['https://example.com/hook'],
            events: ['signature.document.completed'],
        );
    }

    public function testUpdateWebhookThrowsConflictExceptionOn409(): void
    {
        $this->installMockClient(409, '{"message":"name conflict"}');

        $this->expectException(ConflictException::class);

        TurboWebhooks::updateWebhook(isActive: false);
    }

    // ============================================
    // verifyWebhookSignature
    // ============================================

    private const SECRET = 'whsec_test_secret_xyz';
    private const BODY = '{"event":"signature.document.completed","documentId":"doc-1"}';
    private const NOW_SECONDS = 1747000000;

    private static function sign(string $body, string $timestamp, string $secret): string
    {
        return 'sha256=' . hash_hmac('sha256', "{$timestamp}.{$body}", $secret);
    }

    public function testVerifyAcceptsValidSignatureWithinWindow(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertTrue(
            verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300, self::NOW_SECONDS),
        );
    }

    public function testVerifyRejectsTamperedBody(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(
            verifyWebhookSignature(self::BODY . 'tampered', $sig, $ts, self::SECRET, 300, self::NOW_SECONDS),
        );
    }

    public function testVerifyRejectsStaleTimestamp(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        // Current time 301 seconds ahead — past 300s tolerance
        $this->assertFalse(
            verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300, self::NOW_SECONDS + 301),
        );
    }

    public function testVerifyRejectsFutureTimestamp(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(
            verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300, self::NOW_SECONDS - 301),
        );
    }

    public function testVerifyZeroToleranceDisablesCheck(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertTrue(
            verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 0, self::NOW_SECONDS + 99999),
        );
    }

    /** A negative tolerance used to skip the window check (`> 0`), accepting any replayed delivery. */
    public function testVerifyNegativeToleranceFailsClosed(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        foreach ([-1, -300, -0.5] as $tolerance) {
            $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, $tolerance, self::NOW_SECONDS));
            $this->assertFalse(
                verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, $tolerance, self::NOW_SECONDS + 99999),
            );
        }
    }

    /**
     * Under strict_types an `int` parameter threw TypeError on a string or float, breaking the
     * "never throws" contract. Like the JS, Python and Ruby helpers, a number is accepted and a
     * string (numeric strings included) returns false; like Python, NaN and INF also return false.
     *
     * @return array<string, array{mixed}>
     */
    public static function invalidToleranceProvider(): array
    {
        return [
            'numeric string' => ['300'],
            'non-numeric string' => ['abc'],
            'null' => [null],
            'bool' => [true],
            'array' => [[300]],
            'NaN' => [NAN],
            'infinity' => [INF],
        ];
    }

    #[\PHPUnit\Framework\Attributes\DataProvider('invalidToleranceProvider')]
    public function testVerifyRejectsNonNumberToleranceWithoutThrowing(mixed $tolerance): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, $tolerance, self::NOW_SECONDS));
    }

    /** @return array<string, array{mixed}> */
    public static function invalidNowProvider(): array
    {
        return [
            'numeric string' => [(string) self::NOW_SECONDS],
            'non-numeric string' => ['now'],
            'bool' => [true],
            'array' => [[self::NOW_SECONDS]],
            'NaN' => [NAN],
            'infinity' => [INF],
        ];
    }

    #[\PHPUnit\Framework\Attributes\DataProvider('invalidNowProvider')]
    public function testVerifyRejectsNonNumberNowWithoutThrowing(mixed $now): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300, $now));
    }

    /** With the timestamp check disabled (tolerance 0), `now` is never read, as in JS, Python and Ruby. */
    public function testVerifyIgnoresInvalidNowWhenToleranceIsZero(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertTrue(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 0, 'not-a-time'));
    }

    public function testVerifyAcceptsFloatToleranceAndNow(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertTrue(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300.0, self::NOW_SECONDS + 0.5));
        $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, $ts, self::SECRET, 300.0, self::NOW_SECONDS + 300.5));
    }

    public function testVerifyRejectsEmptySignature(): void
    {
        $this->assertFalse(
            verifyWebhookSignature(self::BODY, '', (string) self::NOW_SECONDS, self::SECRET),
        );
    }

    public function testVerifyRejectsEmptyTimestamp(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, '', self::SECRET));
    }

    public function testVerifyRejectsEmptySecret(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(verifyWebhookSignature(self::BODY, $sig, $ts, ''));
    }

    public function testVerifyRejectsNonNumericTimestamp(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $sig = self::sign(self::BODY, $ts, self::SECRET);
        $this->assertFalse(
            verifyWebhookSignature(self::BODY, $sig, 'not-a-number', self::SECRET, 300, self::NOW_SECONDS),
        );
    }

    public function testVerifyRejectsNonAsciiSignatureWithoutThrowing(): void
    {
        $ts = (string) self::NOW_SECONDS;
        foreach (["sha256=\u{e9}", 'sha256=' . str_repeat("\u{e9}", 32), "sha256=\xFF"] as $header) {
            $this->assertFalse(verifyWebhookSignature(self::BODY, $header, $ts, self::SECRET, 300, self::NOW_SECONDS));
        }
    }

    public function testVerifyReturnsFalseOnNullOrArrayHeadersWithoutThrowing(): void
    {
        // A missing header arrives as null (e.g. Laravel's $request->header()) and PSR-7's
        // getHeader() returns string[]; with string params this threw TypeError, a 500 not a 401.
        $ts = (string) self::NOW_SECONDS;
        $sig = 'sha256=' . hash_hmac('sha256', "{$ts}." . self::BODY, self::SECRET);
        $cases = [
            'null signature header' => [self::BODY, null, $ts, self::SECRET],
            'array signature header' => [self::BODY, [$sig, $sig], $ts, self::SECRET],
            'null timestamp header' => [self::BODY, $sig, null, self::SECRET],
            'array timestamp header' => [self::BODY, $sig, [$ts], self::SECRET],
            'int timestamp header' => [self::BODY, $sig, self::NOW_SECONDS, self::SECRET],
            'null secret' => [self::BODY, $sig, $ts, null],
            'null body' => [null, $sig, $ts, self::SECRET],
            'array body' => [[self::BODY], $sig, $ts, self::SECRET],
        ];
        foreach ($cases as $name => [$rawBody, $signatureHeader, $timestampHeader, $secret]) {
            $this->assertFalse(
                verifyWebhookSignature($rawBody, $signatureHeader, $timestampHeader, $secret, 300, self::NOW_SECONDS),
                $name
            );
        }
    }

    public function testVerifyRejectsLengthMismatchedSignature(): void
    {
        $ts = (string) self::NOW_SECONDS;
        $this->assertFalse(
            verifyWebhookSignature(self::BODY, 'sha256=short', $ts, self::SECRET, 300, self::NOW_SECONDS),
        );
    }

    // ============================================
    // WEBHOOK EVENT ENUM
    // ============================================

    /**
     * Drift guard: if the backend adds an event, WebhookEvent must grow with it.
     */
    public function testWebhookEventAllReturnsExactlyTheEightWireStrings(): void
    {
        $expected = [
            'signature.document.sent',
            'signature.document.viewed',
            'signature.document.recipient_signed',
            'signature.document.signed',
            'signature.document.completed',
            'signature.document.finalization_failed',
            'signature.document.voided',
            'signature.recipient.email_bounced',
        ];

        $this->assertSame($expected, WebhookEvent::all());
        $this->assertCount(8, WebhookEvent::cases());
        $this->assertSame($expected, WebhookEvent::values());
    }

    public function testEachWebhookEventCaseMapsToItsWireString(): void
    {
        $this->assertSame('signature.document.sent', WebhookEvent::SENT->value);
        $this->assertSame('signature.document.viewed', WebhookEvent::VIEWED->value);
        $this->assertSame('signature.document.recipient_signed', WebhookEvent::RECIPIENT_SIGNED->value);
        $this->assertSame('signature.document.signed', WebhookEvent::SIGNED->value);
        $this->assertSame('signature.document.completed', WebhookEvent::COMPLETED->value);
        $this->assertSame(
            'signature.document.finalization_failed',
            WebhookEvent::FINALIZATION_FAILED->value,
        );
        $this->assertSame('signature.document.voided', WebhookEvent::VOIDED->value);
        $this->assertSame('signature.recipient.email_bounced', WebhookEvent::EMAIL_BOUNCED->value);
    }

    /**
     * Non-breaking: createWebhook() still takes array<int, string>, so an event
     * the SDK has never heard of remains a legal argument.
     */
    public function testCreateWebhookStillAcceptsRawEventStrings(): void
    {
        $reflection = new ReflectionClass(TurboWebhooks::class);
        $events = $reflection->getMethod('createWebhook')->getParameters()[1];

        $this->assertSame('events', $events->getName());
        $this->assertSame('array', (string) $events->getType());
    }
}
