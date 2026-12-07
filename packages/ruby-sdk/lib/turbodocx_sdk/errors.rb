# frozen_string_literal: true

module TurboDocxSdk
  # Base error class for all TurboDocx SDK errors.
  class TurboDocxError < StandardError
    attr_reader :status_code, :code

    def initialize(message = "TurboDocx API error", status_code: nil, code: nil)
      @status_code = status_code
      @code = code
      super(message)
    end
  end

  # Raised when authentication fails (HTTP 401).
  class AuthenticationError < TurboDocxError
    def initialize(message = "Authentication failed", code: nil)
      super(message, status_code: 401, code: code || "AUTHENTICATION_ERROR")
    end
  end

  # Raised when the caller is authenticated but lacks the required permissions (HTTP 403).
  class AuthorizationError < TurboDocxError
    def initialize(message = "Forbidden: API key lacks required permissions", code: nil)
      super(message, status_code: 403, code: code || "AUTHORIZATION_ERROR")
    end
  end

  # Raised when request validation fails (HTTP 400).
  class ValidationError < TurboDocxError
    def initialize(message, code: nil)
      super(message, status_code: 400, code: code || "VALIDATION_ERROR")
    end
  end

  # Raised when the requested resource is not found (HTTP 404).
  class NotFoundError < TurboDocxError
    def initialize(message = "Resource not found", code: nil)
      super(message, status_code: 404, code: code || "NOT_FOUND")
    end
  end

  # Raised when a request conflicts with the current resource state (HTTP 409).
  class ConflictError < TurboDocxError
    def initialize(message = "Conflict with existing resource", code: nil)
      super(message, status_code: 409, code: code || "CONFLICT")
    end
  end

  # Raised by TurboQuote.accept_quote when the quote is already accepted (HTTP 409).
  class QuoteAlreadyAcceptedError < ConflictError
    def initialize(message = "This quote is already accepted.", code: nil)
      super(message, code: code || "QUOTE_ALREADY_ACCEPTED")
    end
  end

  # Raised by TurboQuote.accept_quote when the quote's signature is not complete (HTTP 400).
  class QuoteNotSignedError < ValidationError
    def initialize(message = "This quote can't be marked as accepted until its signature is complete.", code: nil)
      super(message, code: code || "QUOTE_NOT_SIGNED")
    end
  end

  # Raised when rate limit is exceeded (HTTP 429).
  class RateLimitError < TurboDocxError
    def initialize(message = "Rate limit exceeded", code: nil)
      super(message, status_code: 429, code: code || "RATE_LIMIT_EXCEEDED")
    end
  end

  # Raised on network/connection failures (no HTTP status).
  class NetworkError < TurboDocxError
    def initialize(message)
      super(message, status_code: nil, code: "NETWORK_ERROR")
    end
  end
end
