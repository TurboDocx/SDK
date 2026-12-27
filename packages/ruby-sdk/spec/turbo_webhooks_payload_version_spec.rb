# frozen_string_literal: true

require "spec_helper"
require_relative "../lib/turbodocx_sdk/turbo_webhooks"

RSpec.describe TurboDocxSdk::TurboWebhooks, "payload versions" do
  let(:mock_client) { instance_double(TurboDocxSdk::HttpClient) }
  let(:urls) { ["https://example.com/hook"] }
  let(:events) { ["quote.accepted"] }

  before do
    described_class.instance_variable_set(:@client, mock_client)
    allow(mock_client).to receive(:post).and_return("data" => { "id" => "wh-1" })
    allow(mock_client).to receive(:patch).and_return("data" => {})
  end

  after { described_class.instance_variable_set(:@client, nil) }

  it "omits legacyFormat on create and update when unset or nil" do
    described_class.create_webhook(urls: urls, events: events)
    described_class.create_webhook(urls: urls, events: events, legacy_format: nil)
    described_class.update_webhook(is_active: true)
    described_class.update_webhook(is_active: true, legacy_format: nil)

    expect(mock_client).to have_received(:post).twice.with(
      "/api/webhooks", { "name" => "signature", "urls" => urls, "events" => events }
    )
    expect(mock_client).to have_received(:patch).twice.with("/api/webhooks/signature", { "isActive" => true })
  end

  [false, true].each do |legacy_format|
    it "sends legacyFormat #{legacy_format} on create and update" do
      described_class.create_webhook(urls: urls, events: events, legacy_format: legacy_format)
      described_class.update_webhook(legacy_format: legacy_format)

      expect(mock_client).to have_received(:post).with(
        "/api/webhooks",
        { "name" => "signature", "urls" => urls, "events" => events, "legacyFormat" => legacy_format }
      )
      expect(mock_client).to have_received(:patch).with(
        "/api/webhooks/signature", { "legacyFormat" => legacy_format }
      )
    end
  end

  it "reads legacyFormat back" do
    allow(mock_client).to receive(:get).and_return("legacyFormat" => false)

    expect(described_class.get_webhook["legacyFormat"]).to be(false)
  end

  it "lists the subscribable events by product" do
    products = [{ "key" => "turboquote", "events" => [{ "name" => "quote.accepted" }] }]
    allow(mock_client).to receive(:get).with("/api/webhooks/events").and_return("products" => products)

    expect(described_class.list_webhook_events).to eq(products)
  end
end
