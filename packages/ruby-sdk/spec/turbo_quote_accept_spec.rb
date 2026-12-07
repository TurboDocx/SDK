# frozen_string_literal: true

require "spec_helper"

# TurboQuote#accept_quote ("Mark as accepted") specs.
#
# Mirrors the js-sdk turboquote-accept suite case-for-case, per the cross-SDK test-parity rule.
RSpec.describe TurboDocxSdk::TurboQuote do
  let(:mock_client) { instance_double(TurboDocxSdk::HttpClient) }

  before do
    described_class.instance_variable_set(:@client, nil)
    allow(TurboDocxSdk::HttpClient).to receive(:new).and_return(mock_client)
    described_class.configure(api_key: "test-key", org_id: "org-1")
  end

  describe ".accept_quote" do
    it "posts an empty body and unwraps the quote with the acceptance fields" do
      expect(mock_client).to receive(:post).with("/v1/quotes/q-1/accept", {}).and_return(
        {
          "result" => {
            "id" => "q-1", "status" => "accepted", "signatureStatus" => "completed",
            "acceptedAt" => "2026-12-01T10:00:00.000Z", "acceptedAfterExpiry" => true, "acceptedBy" => "u-1"
          },
          "message" => "Quote marked as accepted"
        }
      )

      quote = described_class.accept_quote("q-1")

      expect(quote["status"]).to eq("accepted")
      expect(quote["acceptedAfterExpiry"]).to be(true)
      expect(quote["acceptedBy"]).to eq("u-1")
    end

    it "raises QuoteAlreadyAcceptedError (a ConflictError) on 409 QUOTE_ALREADY_ACCEPTED" do
      allow(mock_client).to receive(:post).and_raise(
        TurboDocxSdk::ConflictError.new("already", code: "QUOTE_ALREADY_ACCEPTED")
      )

      expect { described_class.accept_quote("q-1") }.to raise_error(TurboDocxSdk::QuoteAlreadyAcceptedError) do |e|
        expect(e).to be_a(TurboDocxSdk::ConflictError)
        expect(e.code).to eq("QUOTE_ALREADY_ACCEPTED")
        expect(e.status_code).to eq(409)
      end
    end

    it "raises QuoteNotSignedError (a ValidationError) on 400 QUOTE_NOT_SIGNED" do
      allow(mock_client).to receive(:post).and_raise(
        TurboDocxSdk::ValidationError.new("not signed", code: "QUOTE_NOT_SIGNED")
      )

      expect { described_class.accept_quote("q-1") }.to raise_error(TurboDocxSdk::QuoteNotSignedError) do |e|
        expect(e).to be_a(TurboDocxSdk::ValidationError)
        expect(e.status_code).to eq(400)
      end
    end

    it "passes other errors through unchanged" do
      allow(mock_client).to receive(:post).and_raise(TurboDocxSdk::NotFoundError.new("Quote not found", code: "QUOTE_NOT_FOUND"))
      expect { described_class.accept_quote("q-1") }.to raise_error(TurboDocxSdk::NotFoundError)

      allow(mock_client).to receive(:post).and_raise(
        TurboDocxSdk::ValidationError.new("nope", code: "CANNOT_ACCEPT_QUOTE")
      )
      expect { described_class.accept_quote("q-1") }.to raise_error(TurboDocxSdk::ValidationError) do |e|
        expect(e).not_to be_a(TurboDocxSdk::QuoteNotSignedError)
        expect(e.code).to eq("CANNOT_ACCEPT_QUOTE")
      end
    end
  end
end
