package turbodocx

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

// Mirrors the js-sdk turboquote-accept suite case-for-case, per the cross-SDK test-parity rule.
func TestQuoteClient_AcceptQuote(t *testing.T) {
	t.Run("posts an empty body and unwraps the quote with the acceptance fields", func(t *testing.T) {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			assert.Equal(t, "POST", r.Method)
			assert.Equal(t, "/v1/quotes/q-1/accept", r.URL.Path)
			var body map[string]interface{}
			json.NewDecoder(r.Body).Decode(&body)
			assert.Empty(t, body)

			w.Header().Set("Content-Type", "application/json")
			json.NewEncoder(w).Encode(map[string]interface{}{
				"result": map[string]interface{}{
					"id": "q-1", "status": "accepted", "acceptedAt": "2026-12-01T10:00:00.000Z",
					"acceptedAfterExpiry": true, "acceptedBy": "u-1", "signatureStatus": "completed",
					"signatureCompletedAt": "2026-12-01T10:00:00.000Z",
				},
				"message": "Quote marked as accepted",
			})
		}))
		defer server.Close()

		result, err := newTestQuoteClient(t, server.URL).AcceptQuote(context.Background(), "q-1")

		require.NoError(t, err)
		assert.Equal(t, QuoteStatusAccepted, result.Status)
		require.NotNil(t, result.AcceptedAfterExpiry)
		assert.True(t, *result.AcceptedAfterExpiry)
		require.NotNil(t, result.AcceptedBy)
		assert.Equal(t, "u-1", *result.AcceptedBy)
		require.NotNil(t, result.SignatureStatus)
		assert.Equal(t, "completed", *result.SignatureStatus)
		require.NotNil(t, result.AcceptedAt)
		require.NotNil(t, result.SignatureCompletedAt)
	})

	t.Run("409 QUOTE_ALREADY_ACCEPTED is a typed conflict", func(t *testing.T) {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(409)
			json.NewEncoder(w).Encode(map[string]interface{}{"error": "This quote is already accepted.", "code": "QUOTE_ALREADY_ACCEPTED"})
		}))
		defer server.Close()

		_, err := newTestQuoteClient(t, server.URL).AcceptQuote(context.Background(), "q-1")

		var accepted *QuoteAlreadyAcceptedError
		require.True(t, errors.As(err, &accepted))
		var conflict *ConflictError
		assert.True(t, errors.As(err, &conflict))
		assert.Equal(t, "QUOTE_ALREADY_ACCEPTED", accepted.Code)
		assert.Equal(t, 409, accepted.StatusCode)
	})

	t.Run("400 QUOTE_NOT_SIGNED is a typed validation error", func(t *testing.T) {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(400)
			json.NewEncoder(w).Encode(map[string]interface{}{"error": "not signed", "code": "QUOTE_NOT_SIGNED"})
		}))
		defer server.Close()

		_, err := newTestQuoteClient(t, server.URL).AcceptQuote(context.Background(), "q-1")

		var notSigned *QuoteNotSignedError
		require.True(t, errors.As(err, &notSigned))
		var validation *ValidationError
		assert.True(t, errors.As(err, &validation))
		assert.Equal(t, 400, notSigned.StatusCode)
	})

	t.Run("other errors pass through unchanged", func(t *testing.T) {
		server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(400)
			json.NewEncoder(w).Encode(map[string]interface{}{"error": "nope", "code": "CANNOT_ACCEPT_QUOTE"})
		}))
		defer server.Close()

		_, err := newTestQuoteClient(t, server.URL).AcceptQuote(context.Background(), "q-1")

		var notSigned *QuoteNotSignedError
		assert.False(t, errors.As(err, &notSigned))
		var validation *ValidationError
		require.True(t, errors.As(err, &validation))
		assert.Equal(t, "CANNOT_ACCEPT_QUOTE", validation.Code)
	})
}
