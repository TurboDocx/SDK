<?php

declare(strict_types=1);

namespace TurboDocx\Tests\Unit;

use GuzzleHttp\Psr7\Response;
use PHPUnit\Framework\TestCase;
use ReflectionClass;
use TurboDocx\TurboWebhooks;

final class TurboWebhooksPayloadVersionTest extends TestCase
{
    use EmbeddedSigningTestSupport;

    private const URLS = ['https://example.com/hook'];
    private const EVENTS = ['quote.accepted'];

    protected function tearDown(): void
    {
        $this->setClient(null);
    }

    private function setClient(mixed $client): void
    {
        $prop = (new ReflectionClass(TurboWebhooks::class))->getProperty('client');
        $prop->setAccessible(true);
        $prop->setValue(null, $client);
    }

    /** @param array<string, mixed> $body */
    private function respond(array ...$body): void
    {
        $this->setClient($this->makeMockClient(
            array_map(fn(array $b) => new Response(200, [], (string) json_encode($b)), $body),
            true,
        ));
    }

    public function testOmitsLegacyFormatWhenUnset(): void
    {
        $envelope = ['data' => ['id' => 'wh-1'], 'message' => 'ok'];
        $this->respond($envelope, $envelope);

        TurboWebhooks::createWebhook(self::URLS, self::EVENTS);
        TurboWebhooks::updateWebhook(isActive: true);

        $this->assertArrayNotHasKey('legacyFormat', $this->capturedJsonBody(0));
        $this->assertArrayNotHasKey('legacyFormat', $this->capturedJsonBody(1));
    }

    public function testSendsLegacyFormatWhenSet(): void
    {
        foreach ([false, true] as $legacyFormat) {
            $envelope = ['data' => ['id' => 'wh-1'], 'message' => 'ok'];
            $this->respond($envelope, $envelope);

            TurboWebhooks::createWebhook(self::URLS, self::EVENTS, $legacyFormat);
            TurboWebhooks::updateWebhook(legacyFormat: $legacyFormat);

            $this->assertSame($legacyFormat, $this->capturedJsonBody(0)['legacyFormat']);
            $this->assertSame(['legacyFormat' => $legacyFormat], $this->capturedJsonBody(1));
        }
    }

    public function testGetWebhookReadsLegacyFormatBack(): void
    {
        $this->respond(['data' => ['legacyFormat' => false]]);

        $this->assertFalse(TurboWebhooks::getWebhook()['legacyFormat']);
    }

    public function testListWebhookEventsReturnsProducts(): void
    {
        $products = [['key' => 'turboquote', 'label' => 'TurboQuote', 'events' => [['name' => 'quote.accepted']]]];
        $this->respond(['data' => ['products' => $products]]);

        $this->assertSame($products, TurboWebhooks::listWebhookEvents());
        $this->assertSame('/api/webhooks/events', $this->requestHistory[0]['request']->getUri()->getPath());
    }
}
