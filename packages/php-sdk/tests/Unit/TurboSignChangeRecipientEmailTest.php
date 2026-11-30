<?php

declare(strict_types=1);

namespace TurboDocx\Tests\Unit;

use GuzzleHttp\Client;
use GuzzleHttp\Handler\MockHandler;
use GuzzleHttp\HandlerStack;
use GuzzleHttp\Middleware;
use GuzzleHttp\Psr7\Response;
use PHPUnit\Framework\TestCase;
use ReflectionClass;
use TurboDocx\Config\HttpClientConfig;
use TurboDocx\TurboSign;
use TurboDocx\Types\Responses\ChangeRecipientEmailResponse;

/**
 * Fix signer email: the old signing link is revoked and a fresh request goes out when it is their turn.
 */
final class TurboSignChangeRecipientEmailTest extends TestCase
{
    /** @var array<int, array<string, mixed>> */
    private array $history = [];

    private function configureWithResponse(string $responseBody): void
    {
        TurboSign::configure(new HttpClientConfig(
            apiKey: 'TDX-test',
            orgId: 'org-1',
            senderEmail: 'sender@company.com',
        ));

        $signRef = new ReflectionClass(TurboSign::class);
        $clientProp = $signRef->getProperty('client');
        $clientProp->setAccessible(true);
        $httpClient = $clientProp->getValue();

        $this->history = [];
        $stack = HandlerStack::create(new MockHandler([new Response(200, [], $responseBody)]));
        $stack->push(Middleware::history($this->history));
        $guzzle = new Client(['handler' => $stack, 'base_uri' => 'http://localhost/']);

        $httpRef = new ReflectionClass($httpClient);
        $guzzleProp = $httpRef->getProperty('client');
        $guzzleProp->setAccessible(true);
        $guzzleProp->setValue($httpClient, $guzzle);
    }

    public function testPatchesTheNewAddressAndReturnsWhetherItWasResent(): void
    {
        $this->configureWithResponse((string) json_encode(['data' => [
            'recipientId' => 'rec-1',
            'email' => 'dana@example.com',
            'resent' => true,
            'notResentReason' => null,
        ]]));

        $result = TurboSign::changeRecipientEmail('doc-123', 'rec-1', 'dana@example.com');

        $this->assertInstanceOf(ChangeRecipientEmailResponse::class, $result);
        $this->assertSame('rec-1', $result->recipientId);
        $this->assertSame('dana@example.com', $result->email);
        $this->assertTrue($result->resent);
        $this->assertNull($result->notResentReason);

        $request = $this->history[0]['request'];
        $this->assertSame('PATCH', $request->getMethod());
        $this->assertStringEndsWith('/turbosign/documents/doc-123/recipients/rec-1/email', $request->getUri()->getPath());
        $this->assertSame(['email' => 'dana@example.com'], json_decode((string) $request->getBody(), true));
    }

    public function testReportsWhyNothingWasResent(): void
    {
        $this->configureWithResponse((string) json_encode(['data' => [
            'recipientId' => 'rec-2',
            'email' => 'lee@example.com',
            'resent' => false,
            'notResentReason' => 'not_their_turn',
        ]]));

        $result = TurboSign::changeRecipientEmail('doc-123', 'rec-2', 'lee@example.com');

        $this->assertFalse($result->resent);
        $this->assertSame('not_their_turn', $result->notResentReason);
    }
}
