/**
 * TurboQuote acceptQuote ("Mark as accepted") and the late-signature fields.
 */

import { TurboQuote } from "../src/modules/quote";
import { HttpClient } from "../src/http";
import { ConflictError, ValidationError, NotFoundError } from "../src/utils/errors";
import { QuoteAlreadyAcceptedError, QuoteNotSignedError } from "../src/utils/errors";
import type { Quote } from "../src/types/quote";

jest.mock("../src/http", () => {
  const actual = jest.requireActual("../src/http");
  return { ...actual, HttpClient: jest.fn() };
});

const MockedHttpClient = HttpClient as jest.MockedClass<typeof HttpClient>;

describe("TurboQuote.acceptQuote", () => {
  let mockClient: { get: jest.Mock; post: jest.Mock };

  beforeEach(() => {
    jest.clearAllMocks();
    (TurboQuote as any).client = undefined;
    mockClient = { get: jest.fn(), post: jest.fn() };
    MockedHttpClient.mockImplementation(() => mockClient as any);
    TurboQuote.configure({ apiKey: "test-key", orgId: "org-1" } as any);
  });

  it("posts to /v1/quotes/:id/accept with an empty body and unwraps the quote", async () => {
    mockClient.post.mockResolvedValue({
      result: { id: "q-1", status: "accepted", acceptedAt: "2026-12-01T10:00:00.000Z", acceptedAfterExpiry: true, acceptedBy: "u-1" },
      message: "Quote marked as accepted",
    });

    const quote = await TurboQuote.acceptQuote("q-1");

    expect(mockClient.post).toHaveBeenCalledWith("/v1/quotes/q-1/accept", {});
    expect(quote.status).toBe("accepted");
    expect(quote.acceptedAfterExpiry).toBe(true);
    expect(quote.acceptedBy).toBe("u-1");
  });

  it("throws QuoteAlreadyAcceptedError (a ConflictError) on 409 QUOTE_ALREADY_ACCEPTED", async () => {
    mockClient.post.mockRejectedValue(new ConflictError("This quote is already accepted.", "QUOTE_ALREADY_ACCEPTED"));

    const err = await TurboQuote.acceptQuote("q-1").catch((e) => e);

    expect(err).toBeInstanceOf(QuoteAlreadyAcceptedError);
    expect(err).toBeInstanceOf(ConflictError);
    expect(err.code).toBe("QUOTE_ALREADY_ACCEPTED");
    expect(err.statusCode).toBe(409);
  });

  it("throws QuoteNotSignedError (a ValidationError) on 400 QUOTE_NOT_SIGNED", async () => {
    mockClient.post.mockRejectedValue(new ValidationError("not signed", "QUOTE_NOT_SIGNED"));

    const err = await TurboQuote.acceptQuote("q-1").catch((e) => e);

    expect(err).toBeInstanceOf(QuoteNotSignedError);
    expect(err).toBeInstanceOf(ValidationError);
    expect(err.statusCode).toBe(400);
  });

  it("passes other errors through unchanged", async () => {
    const notFound = new NotFoundError("Quote not found", "QUOTE_NOT_FOUND");
    mockClient.post.mockRejectedValue(notFound);

    await expect(TurboQuote.acceptQuote("q-1")).rejects.toBe(notFound);

    const other = new ValidationError("nope", "CANNOT_ACCEPT_QUOTE");
    mockClient.post.mockRejectedValue(other);
    await expect(TurboQuote.acceptQuote("q-1")).rejects.toBe(other);
  });

  it("types the signature and acceptance fields on Quote", () => {
    const quote = {
      signatureStatus: "completed",
      signatureExpiresAt: null,
      signatureCompletedAt: "2026-12-01T10:00:00.000Z",
      acceptedAt: "2026-12-01T10:00:00.000Z",
      acceptedAfterExpiry: false,
      acceptedBy: null,
    } as Partial<Quote>;
    expect(quote.signatureStatus).toBe("completed");
  });
});
