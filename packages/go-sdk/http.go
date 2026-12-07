package turbodocx

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"mime/multipart"
	"net/http"
	"net/textproto"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// FileTypeInfo contains detected file type information
type FileTypeInfo struct {
	MimeType  string
	Extension string
}

// DetectFileType detects file type from magic bytes
func DetectFileType(fileBytes []byte) FileTypeInfo {
	if len(fileBytes) < 4 {
		return FileTypeInfo{MimeType: "application/octet-stream", Extension: "bin"}
	}

	// PDF: %PDF (0x25 0x50 0x44 0x46)
	if fileBytes[0] == 0x25 && fileBytes[1] == 0x50 && fileBytes[2] == 0x44 && fileBytes[3] == 0x46 {
		return FileTypeInfo{MimeType: "application/pdf", Extension: "pdf"}
	}

	// PNG: 0x89 0x50 0x4E 0x47
	if fileBytes[0] == 0x89 && fileBytes[1] == 0x50 && fileBytes[2] == 0x4E && fileBytes[3] == 0x47 {
		return FileTypeInfo{MimeType: "image/png", Extension: "png"}
	}

	// JPEG: 0xFF 0xD8 0xFF
	if fileBytes[0] == 0xFF && fileBytes[1] == 0xD8 && fileBytes[2] == 0xFF {
		return FileTypeInfo{MimeType: "image/jpeg", Extension: "jpg"}
	}

	// GIF: GIF8 (0x47 0x49 0x46 0x38)
	if fileBytes[0] == 0x47 && fileBytes[1] == 0x49 && fileBytes[2] == 0x46 && fileBytes[3] == 0x38 {
		return FileTypeInfo{MimeType: "image/gif", Extension: "gif"}
	}

	// WebP: RIFF....WEBP
	if len(fileBytes) >= 12 && fileBytes[0] == 0x52 && fileBytes[1] == 0x49 && fileBytes[2] == 0x46 && fileBytes[3] == 0x46 &&
		fileBytes[8] == 0x57 && fileBytes[9] == 0x45 && fileBytes[10] == 0x42 && fileBytes[11] == 0x50 {
		return FileTypeInfo{MimeType: "image/webp", Extension: "webp"}
	}

	// ZIP-based formats (DOCX, PPTX): starts with PK (0x50 0x4B)
	if fileBytes[0] == 0x50 && fileBytes[1] == 0x4B {
		headerLen := len(fileBytes)
		if headerLen > 2000 {
			headerLen = 2000
		}
		header := string(fileBytes[:headerLen])

		// PPTX contains 'ppt/' in the ZIP structure
		if strings.Contains(header, "ppt/") {
			return FileTypeInfo{
				MimeType:  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
				Extension: "pptx",
			}
		}

		// DOCX contains 'word/' in the ZIP structure
		if strings.Contains(header, "word/") {
			return FileTypeInfo{
				MimeType:  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
				Extension: "docx",
			}
		}

		// Default to DOCX for unknown ZIP
		return FileTypeInfo{
			MimeType:  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
			Extension: "docx",
		}
	}

	// Unknown file type
	return FileTypeInfo{MimeType: "application/octet-stream", Extension: "bin"}
}

// HTTPClient handles HTTP requests to the TurboDocx API
type HTTPClient struct {
	client  *http.Client
	config  ClientConfig
	baseURL string
}

// NewHTTPClient creates a new HTTP client
func NewHTTPClient(config ClientConfig) *HTTPClient {
	return &HTTPClient{
		client: &http.Client{
			Timeout: 30 * time.Second,
		},
		config:  config,
		baseURL: config.BaseURL,
	}
}

// GetSenderConfig returns the sender email and name configuration
func (c *HTTPClient) GetSenderConfig() (senderEmail, senderName string) {
	return c.config.SenderEmail, c.config.SenderName
}

// TurboDocxError represents a base API error
type TurboDocxError struct {
	Message    string `json:"message"`
	StatusCode int    `json:"statusCode"`
	Code       string `json:"code,omitempty"`
}

func (e *TurboDocxError) Error() string {
	if e.Code != "" {
		return fmt.Sprintf("TurboDocx API error [%s]: %s (status %d)", e.Code, e.Message, e.StatusCode)
	}
	return fmt.Sprintf("TurboDocx API error: %s (status %d)", e.Message, e.StatusCode)
}

// AuthenticationError is raised when authentication fails (HTTP 401)
type AuthenticationError struct {
	TurboDocxError
}

// AuthorizationError is raised when the caller is authenticated but lacks
// the permissions required by the route (HTTP 403).
type AuthorizationError struct {
	TurboDocxError
}

// ValidationError is raised when validation fails (HTTP 400)
type ValidationError struct {
	TurboDocxError
}

// NotFoundError is raised when resource is not found (HTTP 404)
type NotFoundError struct {
	TurboDocxError
}

// ConflictError is raised when a request conflicts with the current state of
// the target resource (HTTP 409). The most common case for the webhook routes
// is attempting to create or rename a webhook to a name that already exists
// for the org.
type ConflictError struct {
	TurboDocxError
}

// QuoteAlreadyAcceptedError is returned by AcceptQuote when the quote is already
// accepted (HTTP 409, QUOTE_ALREADY_ACCEPTED). errors.As also matches *ConflictError.
type QuoteAlreadyAcceptedError struct {
	ConflictError
}

// Unwrap lets errors.As match the underlying *ConflictError.
func (e *QuoteAlreadyAcceptedError) Unwrap() error { return &e.ConflictError }

// QuoteNotSignedError is returned by AcceptQuote when the quote's signature is not
// complete (HTTP 400, QUOTE_NOT_SIGNED). errors.As also matches *ValidationError.
type QuoteNotSignedError struct {
	ValidationError
}

// Unwrap lets errors.As match the underlying *ValidationError.
func (e *QuoteNotSignedError) Unwrap() error { return &e.ValidationError }

// RateLimitError is raised when rate limit is exceeded (HTTP 429)
type RateLimitError struct {
	TurboDocxError
}

// NetworkError is raised when network request fails
type NetworkError struct {
	TurboDocxError
}

// defaultErrorCode is the fallback Code for a status when the API response carries no
// machine-readable code, so Code is always populated and callers can branch on it without
// an empty-string check. An API-supplied code always wins. Kept identical across all six SDKs.
func defaultErrorCode(statusCode int) string {
	switch statusCode {
	case 400:
		return "VALIDATION_ERROR"
	case 401:
		return "AUTHENTICATION_ERROR"
	case 403:
		return "AUTHORIZATION_ERROR"
	case 404:
		return "NOT_FOUND"
	case 409:
		return "CONFLICT"
	case 429:
		return "RATE_LIMIT_EXCEEDED"
	default:
		return ""
	}
}

// mapStatusToError maps an HTTP status code to the appropriate typed error.
func mapStatusToError(baseErr TurboDocxError) error {
	if baseErr.Code == "" {
		baseErr.Code = defaultErrorCode(baseErr.StatusCode)
	}

	switch baseErr.StatusCode {
	case 400:
		return &ValidationError{TurboDocxError: baseErr}
	case 401:
		return &AuthenticationError{TurboDocxError: baseErr}
	case 403:
		return &AuthorizationError{TurboDocxError: baseErr}
	case 404:
		return &NotFoundError{TurboDocxError: baseErr}
	case 409:
		return &ConflictError{TurboDocxError: baseErr}
	case 429:
		return &RateLimitError{TurboDocxError: baseErr}
	default:
		return &baseErr
	}
}

func (c *HTTPClient) setHeaders(req *http.Request, contentType string) {
	// Client-context headers (User-Agent, X-Timezone, Accept-Language,
	// X-Forwarded-For, X-Device-Fingerprint) describe the calling environment so
	// the signature audit trail records real device/location. Set them first so
	// the SDK's own protocol headers below always win over caller context.
	for k, v := range resolveClientContextHeaders(c.config.ClientContext) {
		req.Header.Set(k, v)
	}

	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}

	// API key is sent as Bearer token (backend expects Authorization header)
	if c.config.AccessToken != "" {
		req.Header.Set("Authorization", "Bearer "+c.config.AccessToken)
	} else if c.config.APIKey != "" {
		req.Header.Set("Authorization", "Bearer "+c.config.APIKey)
	}

	// Organization ID header (required by backend)
	if c.config.OrgID != "" {
		req.Header.Set("x-rapiddocx-org-id", c.config.OrgID)
	}
}

func (c *HTTPClient) handleResponse(resp *http.Response, result interface{}) error {
	defer resp.Body.Close()

	body, err := io.ReadAll(resp.Body)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:       "NETWORK_ERROR",
			Message:    fmt.Sprintf("failed to read response body: %v", err),
			StatusCode: 0,
		}}
	}

	if resp.StatusCode >= 400 {
		type errorDetail struct {
			Message string `json:"message"`
		}
		// The API reports failures in a few shapes; read all of them so the caller always gets
		// the actionable reason rather than a generic envelope.
		//
		// `error` is json.RawMessage because it may be a plain string OR a nested object
		// ({"message","code"} — the TurboQuote surface). Typing it as a string would make the
		// whole unmarshal fail on those responses, discarding every field including the message.
		var apiErr struct {
			Message string          `json:"message"`
			Error   json.RawMessage `json:"error"`
			Code    string          `json:"code"`
			Type    string          `json:"type"`
			Data    struct {
				Errors []errorDetail `json:"errors"`
			} `json:"data"`
			Errors []errorDetail `json:"errors"`
		}
		if err := json.Unmarshal(body, &apiErr); err == nil {
			// Per-field/per-row reasons live under data.errors[] (validation) or a top-level
			// errors[] (bulk). These say what to fix; the envelope message does not.
			details := apiErr.Data.Errors
			if len(details) == 0 {
				details = apiErr.Errors
			}
			fieldErrors := make([]string, 0, len(details))
			for _, detail := range details {
				if detail.Message != "" {
					fieldErrors = append(fieldErrors, detail.Message)
				}
			}

			// Decode `error` as either a bare string or a nested object.
			var errorString string
			var nestedError struct {
				Message string `json:"message"`
				Code    string `json:"code"`
			}
			if len(apiErr.Error) > 0 {
				if err := json.Unmarshal(apiErr.Error, &errorString); err != nil {
					_ = json.Unmarshal(apiErr.Error, &nestedError)
				}
			}

			// The specific reason code, so callers can branch on it rather than only on the
			// HTTP class. It appears as `code`, `type`, nested `error.code`, or `error` as a
			// bare string alongside `message` — that last case only counts as a code when a
			// separate `message` exists, since alone the string IS the message.
			code := apiErr.Code
			if code == "" {
				code = apiErr.Type
			}
			if code == "" {
				code = nestedError.Code
			}
			if code == "" && apiErr.Message != "" && errorString != "" {
				code = errorString
			}

			msg := strings.Join(fieldErrors, "; ")
			if msg == "" {
				msg = apiErr.Message
			}
			if msg == "" {
				msg = nestedError.Message
			}
			if msg == "" {
				msg = errorString
			}
			if msg == "" {
				msg = resp.Status
			}
			return mapStatusToError(TurboDocxError{
				Message:    msg,
				StatusCode: resp.StatusCode,
				Code:       code,
			})
		}
		return mapStatusToError(TurboDocxError{
			Message:    resp.Status,
			StatusCode: resp.StatusCode,
		})
	}

	if result != nil && len(body) > 0 {
		// Decode with UseNumber so integers stay as json.Number (not float64)
		// This lets the normalizer distinguish 0/1 integers from other numbers.
		var decoded interface{}
		dec := json.NewDecoder(bytes.NewReader(body))
		dec.UseNumber()
		if err := dec.Decode(&decoded); err != nil {
			return fmt.Errorf("failed to decode response: %w", err)
		}

		// Smart unwrapping: if response has ONLY "data" key, extract it.
		// This handles backend responses that wrap data in { "data": { ... } }
		if m, ok := decoded.(map[string]interface{}); ok {
			if data, exists := m["data"]; exists && len(m) == 1 {
				decoded = data
			}
		}

		// Normalize MySQL type coercion (tinyint booleans, decimal strings)
		normalized := normalizeValue(decoded)

		// Re-marshal the normalized tree and unmarshal into the typed result
		normalizedBytes, err := json.Marshal(normalized)
		if err != nil {
			return fmt.Errorf("failed to re-marshal normalized response: %w", err)
		}
		if err := json.Unmarshal(normalizedBytes, result); err != nil {
			return fmt.Errorf("failed to decode response: %w", err)
		}
	}

	return nil
}

// Get performs a GET request
func (c *HTTPClient) Get(ctx context.Context, path string, result interface{}) error {
	req, err := http.NewRequestWithContext(ctx, "GET", c.baseURL+path, nil)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// GetRaw performs a GET request and returns raw bytes (for file downloads)
func (c *HTTPClient) GetRaw(ctx context.Context, path string) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, "GET", c.baseURL+path, nil)
	if err != nil {
		return nil, &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "")

	resp, err := c.client.Do(req)
	if err != nil {
		return nil, &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}
	defer resp.Body.Close()

	if resp.StatusCode >= 400 {
		return nil, mapStatusToError(TurboDocxError{
			Message:    resp.Status,
			StatusCode: resp.StatusCode,
		})
	}

	return io.ReadAll(resp.Body)
}

// Post performs a POST request with JSON body
func (c *HTTPClient) Post(ctx context.Context, path string, data interface{}, result interface{}) error {
	var body io.Reader
	if data != nil {
		jsonData, err := json.Marshal(data)
		if err != nil {
			return fmt.Errorf("failed to marshal request body: %w", err)
		}
		body = bytes.NewReader(jsonData)
	}

	req, err := http.NewRequestWithContext(ctx, "POST", c.baseURL+path, body)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// Patch performs a PATCH request with JSON body
func (c *HTTPClient) Patch(ctx context.Context, path string, data interface{}, result interface{}) error {
	var body io.Reader
	if data != nil {
		jsonData, err := json.Marshal(data)
		if err != nil {
			return fmt.Errorf("failed to marshal request body: %w", err)
		}
		body = bytes.NewReader(jsonData)
	}

	req, err := http.NewRequestWithContext(ctx, "PATCH", c.baseURL+path, body)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// Put performs a PUT request with JSON body
func (c *HTTPClient) Put(ctx context.Context, path string, data interface{}, result interface{}) error {
	var body io.Reader
	if data != nil {
		jsonData, err := json.Marshal(data)
		if err != nil {
			return fmt.Errorf("failed to marshal request body: %w", err)
		}
		body = bytes.NewReader(jsonData)
	}

	req, err := http.NewRequestWithContext(ctx, "PUT", c.baseURL+path, body)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// Delete performs a DELETE request
func (c *HTTPClient) Delete(ctx context.Context, path string, result interface{}) error {
	req, err := http.NewRequestWithContext(ctx, "DELETE", c.baseURL+path, nil)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "application/json")

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// UploadFile performs a multipart file upload
// file can be either a file path (string) or file content ([]byte)
func (c *HTTPClient) UploadFile(ctx context.Context, path string, file interface{}, fileName string, additionalData map[string]string, result interface{}) error {
	var fileBytes []byte
	var err error

	// Handle file path vs bytes
	switch f := file.(type) {
	case string:
		// File path - read from disk
		fileBytes, err = os.ReadFile(f)
		if err != nil {
			return fmt.Errorf("failed to read file: %w", err)
		}
		if fileName == "" {
			fileName = filepath.Base(f)
		}
	case []byte:
		// Bytes - use directly
		fileBytes = f
		if fileName == "" {
			// Detect extension from content
			detected := DetectFileType(fileBytes)
			fileName = "document." + detected.Extension
		}
	default:
		return fmt.Errorf("file must be a file path (string) or file content ([]byte)")
	}

	// Detect MIME type from file content
	detected := DetectFileType(fileBytes)
	mimeType := detected.MimeType

	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)

	// Create form file part with correct MIME type
	// Using CreatePart instead of CreateFormFile to set proper Content-Type
	h := make(textproto.MIMEHeader)
	h.Set("Content-Disposition", fmt.Sprintf(`form-data; name="file"; filename="%s"`, fileName))
	h.Set("Content-Type", mimeType)

	part, err := writer.CreatePart(h)
	if err != nil {
		return fmt.Errorf("failed to create form file: %w", err)
	}
	if _, err := part.Write(fileBytes); err != nil {
		return fmt.Errorf("failed to write file data: %w", err)
	}

	// Add additional fields
	for key, value := range additionalData {
		if err := writer.WriteField(key, value); err != nil {
			return fmt.Errorf("failed to write field %s: %w", key, err)
		}
	}

	if err := writer.Close(); err != nil {
		return fmt.Errorf("failed to close multipart writer: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, "POST", c.baseURL+path, &buf)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "")
	req.Header.Set("Content-Type", writer.FormDataContentType())

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}

// UploadFileBytes is a convenience method for uploading file bytes
func (c *HTTPClient) UploadFileBytes(ctx context.Context, path string, fileBytes []byte, fileName string, additionalData map[string]string, result interface{}) error {
	return c.UploadFile(ctx, path, fileBytes, fileName, additionalData, result)
}

// UploadFilePath is a convenience method for uploading a file from disk
func (c *HTTPClient) UploadFilePath(ctx context.Context, path string, filePath string, additionalData map[string]string, result interface{}) error {
	return c.UploadFile(ctx, path, filePath, "", additionalData, result)
}

// ProductImageFile represents an image to attach in a multipart product request
type ProductImageFile struct {
	Data     []byte
	FileName string
}

// PostProductMultipart performs a POST multipart request with a "data" JSON field and "images" file parts
func (c *HTTPClient) PostProductMultipart(ctx context.Context, path string, dataJSON []byte, images []ProductImageFile, result interface{}) error {
	return c.doProductMultipart(ctx, "POST", path, dataJSON, images, result)
}

// PostImagesMultipart performs a POST multipart request with "images" file parts only (no "data" field)
func (c *HTTPClient) PostImagesMultipart(ctx context.Context, path string, images []ProductImageFile, result interface{}) error {
	return c.doProductMultipart(ctx, "POST", path, nil, images, result)
}

// PatchProductMultipart performs a PATCH multipart request with a "data" JSON field and "images" file parts
func (c *HTTPClient) PatchProductMultipart(ctx context.Context, path string, dataJSON []byte, images []ProductImageFile, result interface{}) error {
	return c.doProductMultipart(ctx, "PATCH", path, dataJSON, images, result)
}

func (c *HTTPClient) doProductMultipart(ctx context.Context, method, path string, dataJSON []byte, images []ProductImageFile, result interface{}) error {
	var buf bytes.Buffer
	writer := multipart.NewWriter(&buf)

	// Add the "data" field containing the JSON-encoded product fields (none for an images-only upload)
	if dataJSON != nil {
		if err := writer.WriteField("data", string(dataJSON)); err != nil {
			return fmt.Errorf("failed to write data field: %w", err)
		}
	}

	// Add each image as a multipart file part named "images"
	for _, img := range images {
		h := make(textproto.MIMEHeader)
		h.Set("Content-Disposition", fmt.Sprintf(`form-data; name="images"; filename="%s"`, img.FileName))
		detected := DetectFileType(img.Data)
		h.Set("Content-Type", detected.MimeType)

		part, err := writer.CreatePart(h)
		if err != nil {
			return fmt.Errorf("failed to create image part: %w", err)
		}
		if _, err := part.Write(img.Data); err != nil {
			return fmt.Errorf("failed to write image data: %w", err)
		}
	}

	if err := writer.Close(); err != nil {
		return fmt.Errorf("failed to close multipart writer: %w", err)
	}

	req, err := http.NewRequestWithContext(ctx, method, c.baseURL+path, &buf)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("failed to create request: %v", err),
		}}
	}

	c.setHeaders(req, "")
	req.Header.Set("Content-Type", writer.FormDataContentType())

	resp, err := c.client.Do(req)
	if err != nil {
		return &NetworkError{TurboDocxError: TurboDocxError{
			Code:    "NETWORK_ERROR",
			Message: fmt.Sprintf("request failed: %v", err),
		}}
	}

	return c.handleResponse(resp, result)
}
