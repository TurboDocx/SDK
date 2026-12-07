/**
 * TurboQuote Module — Quoting operations
 */

import * as fs from 'fs';
import * as nodePath from 'path';
import { HttpClient, QuoteClientConfig, detectFileType } from '../http';
import { toBlobPart } from '../utils/blob-part';
import { ConflictError, ValidationError, QuoteAlreadyAcceptedError, QuoteNotSignedError } from '../utils/errors';
import type { BulkImportResult, PaginationParams, SuccessResponse } from '../types/quote-shared';
import type {
  Quote,
  QuoteStatusInfo,
  QuotePreparedBy,
  CreateQuoteRequest,
  UpdateQuoteRequest,
  ListQuotesOptions,
  QuoteListResponse,
  SendQuoteRequest,
  SendQuoteWithDeliverableRequest,
  SendQuoteResponse,
  SendQuoteWithDeliverableResponse,
  HandleExpiredQuoteRequest,
  CreateAndSendRequest,
  CreateAndSendResponse,
  DeclineQuoteRequest,
  VoidQuoteRequest,
  ApplyPriceBookResponse,
  QuoteNumberConfig,
  QuoteNumberFormat,
  QuoteSummary,
  QuoteSummaryOptions,
  QuoteCreator,
  NextQuoteNumber,
  DuplicateOptions,
  OpenQuotesResponse,
  LineItemImage,
  QuoteLineItemImagesResponse,
} from '../types/quote';
import type {
  LineItem,
  AddLineItemRequest,
  AddBundleLineItemRequest,
  UpdateLineItemRequest,
  ListLineItemsOptions,
  LineItemListResponse,
} from '../types/quote-line-item';
import type {
  Product,
  CreateProductRequest,
  UpdateProductRequest,
  ListProductsOptions,
  ProductListResponse,
  ProductPrimaryImagesResponse,
  ProductQuoteImagesResponse,
} from '../types/product';
import type {
  PriceBook,
  CreatePriceBookRequest,
  UpdatePriceBookRequest,
  ListPriceBooksOptions,
  PriceBookListResponse,
  ListPriceBookProductsOptions,
  PriceBookProductListResponse,
} from '../types/pricebook';
import type {
  Bundle,
  CreateBundleRequest,
  UpdateBundleRequest,
  ListBundlesOptions,
  BundleListResponse,
} from '../types/bundle';
import type {
  Company,
  CreateCompanyRequest,
  UpdateCompanyRequest,
  ListCompaniesOptions,
  CompanyListResponse,
} from '../types/company';
import type {
  Contact,
  CreateContactRequest,
  UpdateContactRequest,
  ListContactsOptions,
  ListCompanyContactsOptions,
  ContactListResponse,
} from '../types/contact';
import type {
  QuoteTemplate,
  QuoteTemplateListResponse,
  CreateQuoteTemplateRequest,
  UpdateQuoteTemplateRequest,
} from '../types/quote-template';
import type {
  QuoteType,
  CreateQuoteTypeRequest,
  UpdateQuoteTypeRequest,
  ListTypesOptions,
  QuoteTypeListResponse,
} from '../types/quote-type';


function toQueryParams(request?: Record<string, any>): Record<string, string | string[]> | undefined {
  if (!request) return undefined;

  const params: Record<string, string | string[]> = {};
  for (const [key, value] of Object.entries(request)) {
    if (value !== undefined && value !== null) {
      if (typeof value === 'boolean') {
        params[key] = value ? 'true' : 'false';
      } else if (Array.isArray(value)) {
        params[key] = value.map(String);
      } else {
        params[key] = String(value);
      }
    }
  }
  return Object.keys(params).length > 0 ? params : undefined;
}

// Each image is an "images" part: a path is read, a Buffer's type comes from its magic bytes,
// a File goes as is.
function appendImages(formData: FormData, images: Array<string | File | Buffer>): void {
  for (const image of images) {
    if (typeof image === 'string') {
      const fileBuffer = fs.readFileSync(image);
      const detected = detectFileType(fileBuffer);
      const blob = new Blob([toBlobPart(fileBuffer)], { type: detected.mimetype });
      formData.append('images', blob, nodePath.basename(image));
    } else if (image instanceof Buffer) {
      const detected = detectFileType(image);
      const blob = new Blob([toBlobPart(image)], { type: detected.mimetype });
      formData.append('images', blob, `image.${detected.extension}`);
    } else {
      formData.append('images', image as File, (image as File).name);
    }
  }
}

function buildProductFormData(request: Record<string, any>): FormData {
  const formData = new FormData();
  const { images, ...dataFields } = request;

  formData.append('data', JSON.stringify(dataFields));

  if (images) {
    appendImages(formData, images as Array<string | File | Buffer>);
  }

  return formData;
}



export class TurboQuote {
  private static client: HttpClient;

  static configure(config: QuoteClientConfig): void {
    this.client = new HttpClient({
      ...config,
      skipSenderValidation: true,
    });
  }

  private static getClient(): HttpClient {
    if (!this.client) {
      this.client = new HttpClient({ skipSenderValidation: true });
    }
    return this.client;
  }

  // Backend single-entity responses come as { result: T, message?: string }
  // after smartUnwrap strips the outer { data: ... } wrapper.
  private static unwrap<T>(response: { result: T }): T {
    return response.result;
  }

  // Shared POST for the four duplicate endpoints: the copy's name when given, else no body (the
  // API names the copy "Copy of …").
  private static async postDuplicate<T>(path: string, options?: DuplicateOptions): Promise<T> {
    const client = this.getClient();
    const response =
      options?.name !== undefined
        ? await client.post<{ result: T }>(path, { name: options.name })
        : await client.post<{ result: T }>(path);
    return response.result;
  }

  // Shared POST for the six bulk-create endpoints. Body is { rows }; response is
  // { results: BulkImportResult } — partial success (a failed row does not roll
  // back the rest), max 500 rows per request, admin/contributor only.
  private static async bulkImport<TRow>(path: string, rows: TRow[]): Promise<BulkImportResult> {
    const client = this.getClient();
    const response = await client.post<{ results: BulkImportResult }>(path, { rows });
    return response.results;
  }

  // ============================================
  // QUOTE NUMBER CONFIG (admin only)
  // ============================================

  static async getQuoteNumberConfig(): Promise<QuoteNumberConfig> {
    const client = this.getClient();
    const response = await client.get<{ results: QuoteNumberConfig }>('/v1/quotes/number-config');
    return response.results;
  }

  static async updateQuoteNumberConfig(format: QuoteNumberFormat): Promise<QuoteNumberConfig> {
    const client = this.getClient();
    const response = await client.patch<{ results: QuoteNumberConfig }>('/v1/quotes/number-config', format);
    return response.results;
  }

  /**
   * The number the next new quote will get. Read only — the counter doesn't move, so a quote
   * created by someone else in between takes it first. Any role that can create quotes.
   */
  static async getNextQuoteNumber(): Promise<NextQuoteNumber> {
    const client = this.getClient();
    const response = await client.get<{ results: NextQuoteNumber }>('/v1/quotes/number-config/next');
    return response.results;
  }

  // ============================================
  // QUOTES — CRUD
  // ============================================

  static async listQuotes(options?: ListQuotesOptions): Promise<QuoteListResponse> {
    const client = this.getClient();
    return client.get<QuoteListResponse>('/v1/quotes', toQueryParams(options));
  }

  /**
   * The quote list's summary cards (pipeline, win rate, monthly recurring…) for a set of
   * filters. Amounts are in `summaryCurrency`; counts and the win rate cover every currency.
   * The status filter is ignored.
   */
  static async getQuoteSummary(options?: QuoteSummaryOptions): Promise<QuoteSummary> {
    const client = this.getClient();
    const response = await client.get<{ summary: QuoteSummary }>('/v1/quotes/summary', toQueryParams(options));
    return response.summary;
  }

  /** The people and API keys who created the org's quotes — the ids for the `createdBy` filter. */
  static async listQuoteCreators(): Promise<QuoteCreator[]> {
    const client = this.getClient();
    const response = await client.get<{ results: QuoteCreator[] }>('/v1/quotes/creators');
    return response.results;
  }

  static async createQuote(request: CreateQuoteRequest): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Quote }>('/v1/quotes', request));
  }

  static async getQuote(id: string): Promise<Quote> {
    const client = this.getClient();
    const response = await client.get<{
      result: Quote;
      statusInfo?: QuoteStatusInfo;
      preparedBy?: QuotePreparedBy;
    }>(`/v1/quotes/${id}`);
    const quote = response.result;
    if (response.statusInfo) {
      quote.statusInfo = response.statusInfo;
    }
    // preparedBy is a sibling of `result` on the wire; fold it onto the quote so callers read
    // one object (same pattern as statusInfo). It is the resolved "Prepared by" identity —
    // prefer it over `creator` for display.
    if (response.preparedBy) {
      quote.preparedBy = response.preparedBy;
    }
    return quote;
  }

  static async updateQuote(id: string, request: UpdateQuoteRequest): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: Quote }>(`/v1/quotes/${id}`, request));
  }

  /**
   * Delete a quote. A sent quote is refused with a 409 (`CANNOT_DELETE_SENT_QUOTE`) — void it
   * instead — and so is an accepted one (`CANNOT_DELETE_ACCEPTED_QUOTE`).
   */
  static async deleteQuote(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/quotes/${id}`);
  }

  static async duplicateQuote(id: string, options?: DuplicateOptions): Promise<Quote> {
    return this.postDuplicate<Quote>(`/v1/quotes/${id}/duplicate`, options);
  }

  static async applyPriceBook(quoteId: string, priceBookId: string): Promise<ApplyPriceBookResponse> {
    const client = this.getClient();
    const response = await client.post<{ result: Quote; message: string; updatedCount: number; skippedCount: number }>(`/v1/quotes/${quoteId}/apply-pricebook`, { priceBookId });
    return {
      quote: response.result,
      message: response.message,
      updatedCount: response.updatedCount,
      skippedCount: response.skippedCount,
    };
  }

  static async removePriceBook(quoteId: string): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Quote }>(`/v1/quotes/${quoteId}/remove-pricebook`));
  }

  static async downloadQuotePdf(id: string): Promise<ArrayBuffer> {
    const client = this.getClient();
    return client.getRaw(`/v1/quotes/${id}/pdf`);
  }

  // ============================================
  // QUOTES — STATUS TRANSITIONS
  // ============================================

  static async sendQuote(id: string, request?: SendQuoteRequest): Promise<SendQuoteResponse> {
    const client = this.getClient();
    const response = await client.post<{ result: Quote; message: string }>(`/v1/quotes/${id}/send`, request);
    return {
      quote: response.result,
      message: response.message,
    };
  }

  static async sendQuoteWithDeliverable(id: string, request: SendQuoteWithDeliverableRequest): Promise<SendQuoteWithDeliverableResponse> {
    const client = this.getClient();
    const response = await client.post<{ result: Quote; message: string; documentId: string }>(`/v1/quotes/${id}/send-with-deliverable`, request);
    return {
      quote: response.result,
      message: response.message,
      documentId: response.documentId,
    };
  }

  static async declineQuote(id: string, request: DeclineQuoteRequest): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Quote }>(`/v1/quotes/${id}/decline`, request));
  }

  static async voidQuote(id: string, request: VoidQuoteRequest): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Quote }>(`/v1/quotes/${id}/void`, request));
  }

  /**
   * Mark a signed quote as accepted. Fixes a quote that is signed but still Sent (for example one
   * signed after its Valid until date, or before the signature settled it automatically).
   * Throws `QuoteAlreadyAcceptedError` (409) when it is already accepted and
   * `QuoteNotSignedError` (400) when its signature is not complete.
   */
  static async acceptQuote(id: string): Promise<Quote> {
    const client = this.getClient();
    try {
      return this.unwrap(await client.post<{ result: Quote }>(`/v1/quotes/${id}/accept`, {}));
    } catch (error) {
      if (error instanceof ConflictError && error.code === 'QUOTE_ALREADY_ACCEPTED') {
        throw new QuoteAlreadyAcceptedError(error.message);
      }
      if (error instanceof ValidationError && error.code === 'QUOTE_NOT_SIGNED') {
        throw new QuoteNotSignedError(error.message);
      }
      throw error;
    }
  }

  static async handleExpiredQuote(id: string, request: HandleExpiredQuoteRequest): Promise<Quote> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Quote }>(`/v1/quotes/${id}/handle-expired-sent`, request));
  }

  // ============================================
  // LINE ITEMS
  // ============================================

  static async listLineItems(quoteId: string, options?: ListLineItemsOptions): Promise<LineItemListResponse> {
    const client = this.getClient();
    return client.get<LineItemListResponse>(`/v1/quotes/${quoteId}/items`, toQueryParams(options));
  }

  static async addLineItems(quoteId: string, items: AddLineItemRequest | AddLineItemRequest[]): Promise<LineItem[]> {
    const client = this.getClient();
    const payload = Array.isArray(items) ? items : [items];
    const response = await client.post<{ results: LineItem[] }>(`/v1/quotes/${quoteId}/items`, payload);
    return response.results;
  }

  static async addBundleLineItems(quoteId: string, items: AddBundleLineItemRequest | AddBundleLineItemRequest[]): Promise<LineItem[]> {
    const client = this.getClient();
    const payload = Array.isArray(items) ? items : [items];
    const response = await client.post<{ results: LineItem[] }>(`/v1/quotes/${quoteId}/items/bundle`, payload);
    return response.results;
  }

  static async updateLineItem(quoteId: string, itemId: string, request: UpdateLineItemRequest): Promise<LineItem> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: LineItem }>(`/v1/quotes/${quoteId}/items/${itemId}`, request));
  }

  static async removeLineItem(quoteId: string, itemId: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/quotes/${quoteId}/items/${itemId}`);
  }

  // ============================================
  // CUSTOM LINE ITEM IMAGES
  // Up to three per custom item (a line with no catalog product), PNG or JPEG, 2MB each.
  // Changes are allowed on draft quotes only.
  // ============================================

  /** Every custom line item's images (up to three, in order), keyed by line item id. */
  static async getQuoteLineItemImages(quoteId: string): Promise<QuoteLineItemImagesResponse> {
    const client = this.getClient();
    const response = await client.get<{ results: QuoteLineItemImagesResponse }>(`/v1/quotes/${quoteId}/items/images`);
    return response.results;
  }

  /** One custom line item's images, in order. */
  static async getLineItemImages(quoteId: string, itemId: string): Promise<LineItemImage[]> {
    const client = this.getClient();
    const response = await client.get<{ results: LineItemImage[] }>(`/v1/quotes/${quoteId}/items/${itemId}/images`);
    return response.results;
  }

  /** Add images to a custom line item (file paths, Buffers or Files). Returns all of its images. */
  static async addLineItemImages(
    quoteId: string,
    itemId: string,
    images: Array<string | File | Buffer>
  ): Promise<LineItemImage[]> {
    const client = this.getClient();
    const formData = new FormData();
    appendImages(formData, images);
    const response = await client.postFormData<{ results: LineItemImage[] }>(
      `/v1/quotes/${quoteId}/items/${itemId}/images`,
      formData
    );
    return response.results;
  }

  /** Set the order of a custom line item's images, first to last. */
  static async reorderLineItemImages(quoteId: string, itemId: string, imageIds: string[]): Promise<LineItemImage[]> {
    const client = this.getClient();
    const response = await client.put<{ results: LineItemImage[] }>(
      `/v1/quotes/${quoteId}/items/${itemId}/images/order`,
      { imageIds }
    );
    return response.results;
  }

  /** Remove one image from a custom line item. Returns the images left. */
  static async removeLineItemImage(quoteId: string, itemId: string, imageId: string): Promise<LineItemImage[]> {
    const client = this.getClient();
    const response = await client.delete<{ results: LineItemImage[] }>(
      `/v1/quotes/${quoteId}/items/${itemId}/images/${imageId}`
    );
    return response.results;
  }

  // ============================================
  // PRODUCTS
  // ============================================

  static async listProducts(options?: ListProductsOptions): Promise<ProductListResponse> {
    const client = this.getClient();
    return client.get<ProductListResponse>('/v1/products', toQueryParams(options));
  }

  static async createProduct(request: CreateProductRequest): Promise<Product> {
    const client = this.getClient();
    if (request.images && request.images.length > 0) {
      const formData = buildProductFormData(request);
      return this.unwrap(await client.postFormData<{ result: Product }>('/v1/products', formData));
    }
    return this.unwrap(await client.post<{ result: Product }>('/v1/products', request));
  }

  static async bulkCreateProducts(rows: CreateProductRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/products/bulk', rows);
  }

  static async getProduct(id: string): Promise<Product> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: Product }>(`/v1/products/${id}`));
  }

  static async updateProduct(id: string, request: UpdateProductRequest): Promise<Product> {
    const client = this.getClient();
    if (request.images && request.images.length > 0) {
      const formData = buildProductFormData(request);
      return this.unwrap(await client.patchFormData<{ result: Product }>(`/v1/products/${id}`, formData));
    }
    return this.unwrap(await client.patch<{ result: Product }>(`/v1/products/${id}`, request));
  }

  static async deleteProduct(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/products/${id}`);
  }

  static async duplicateProduct(id: string, options?: DuplicateOptions): Promise<Product> {
    return this.postDuplicate<Product>(`/v1/products/${id}/duplicate`, options);
  }

  static async getProductPrimaryImages(productIds: string[]): Promise<ProductPrimaryImagesResponse> {
    const client = this.getClient();
    const response = await client.post<{ results: ProductPrimaryImagesResponse }>('/v1/products/primary-images', { productIds });
    return response.results;
  }

  /** The images each product shows on a quote: up to three, in display order (1–100 product ids). */
  static async getProductQuoteImages(productIds: string[]): Promise<ProductQuoteImagesResponse> {
    const client = this.getClient();
    const response = await client.post<{ results: ProductQuoteImagesResponse }>('/v1/products/quote-images', { productIds });
    return response.results;
  }

  // ============================================
  // PRICE BOOKS
  // ============================================

  static async listPriceBooks(options?: ListPriceBooksOptions): Promise<PriceBookListResponse> {
    const client = this.getClient();
    return client.get<PriceBookListResponse>('/v1/pricebooks', toQueryParams(options));
  }

  static async createPriceBook(request: CreatePriceBookRequest): Promise<PriceBook> {
    const client = this.getClient();
    // Backend requires discountPercent on POST (omitting it returns 400) even though its
    // schema documents a default of 0. Fill that default when the caller omits it so a
    // pricebook with per-product pricing (no blanket discount) just works.
    const body = { ...request, discountPercent: request.discountPercent ?? 0 };
    return this.unwrap(await client.post<{ result: PriceBook }>('/v1/pricebooks', body));
  }

  static async bulkCreatePriceBooks(rows: CreatePriceBookRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/pricebooks/bulk', rows);
  }

  static async getPriceBook(id: string): Promise<PriceBook> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: PriceBook }>(`/v1/pricebooks/${id}`));
  }

  static async updatePriceBook(id: string, request: UpdatePriceBookRequest): Promise<PriceBook> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: PriceBook }>(`/v1/pricebooks/${id}`, request));
  }

  /** Delete a price book. The org's default price book is refused (400 `PriceBookIsDefault`). */
  static async deletePriceBook(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/pricebooks/${id}`);
  }

  static async duplicatePriceBook(id: string, options?: DuplicateOptions): Promise<PriceBook> {
    return this.postDuplicate<PriceBook>(`/v1/pricebooks/${id}/duplicate`, options);
  }

  static async listPriceBookProducts(id: string, options?: ListPriceBookProductsOptions): Promise<PriceBookProductListResponse> {
    const client = this.getClient();
    return client.get<PriceBookProductListResponse>(`/v1/pricebooks/${id}/products`, toQueryParams(options));
  }

  // ============================================
  // BUNDLES
  // ============================================

  static async listBundles(options?: ListBundlesOptions): Promise<BundleListResponse> {
    const client = this.getClient();
    return client.get<BundleListResponse>('/v1/bundles', toQueryParams(options));
  }

  static async createBundle(request: CreateBundleRequest): Promise<Bundle> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Bundle }>('/v1/bundles', request));
  }

  static async bulkCreateBundles(rows: CreateBundleRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/bundles/bulk', rows);
  }

  static async getBundle(id: string): Promise<Bundle> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: Bundle }>(`/v1/bundles/${id}`));
  }

  static async updateBundle(id: string, request: UpdateBundleRequest): Promise<Bundle> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: Bundle }>(`/v1/bundles/${id}`, request));
  }

  static async deleteBundle(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/bundles/${id}`);
  }

  static async duplicateBundle(id: string, options?: DuplicateOptions): Promise<Bundle> {
    return this.postDuplicate<Bundle>(`/v1/bundles/${id}/duplicate`, options);
  }

  // ============================================
  // COMPANIES
  // ============================================

  static async listCompanies(options?: ListCompaniesOptions): Promise<CompanyListResponse> {
    const client = this.getClient();
    return client.get<CompanyListResponse>('/v1/companies', toQueryParams(options));
  }

  static async createCompany(request: CreateCompanyRequest): Promise<Company> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Company }>('/v1/companies', request));
  }

  static async bulkCreateCompanies(rows: CreateCompanyRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/companies/bulk', rows);
  }

  static async getCompany(id: string): Promise<Company> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: Company }>(`/v1/companies/${id}`));
  }

  static async updateCompany(id: string, request: UpdateCompanyRequest): Promise<Company> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: Company }>(`/v1/companies/${id}`, request));
  }

  /**
   * Delete a company and its contacts. Refused with a 409 (`CompanyHasOpenQuotes`) while it has
   * open quotes (draft or sent) — see `getCompanyOpenQuotes`.
   */
  static async deleteCompany(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/companies/${id}`);
  }

  /** The open quotes (draft or sent) for a company: what blocks deleting it. */
  static async getCompanyOpenQuotes(companyId: string): Promise<OpenQuotesResponse> {
    const client = this.getClient();
    return client.get<OpenQuotesResponse>(`/v1/companies/${companyId}/open-quotes`);
  }

  static async listCompanyContacts(companyId: string, options?: ListCompanyContactsOptions): Promise<ContactListResponse> {
    const client = this.getClient();
    return client.get<ContactListResponse>(`/v1/companies/${companyId}/contacts`, toQueryParams(options));
  }

  // ============================================
  // CONTACTS
  // ============================================

  static async listContacts(options?: ListContactsOptions): Promise<ContactListResponse> {
    const client = this.getClient();
    return client.get<ContactListResponse>('/v1/contacts', toQueryParams(options));
  }

  static async createContact(request: CreateContactRequest): Promise<Contact> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: Contact }>('/v1/contacts', request));
  }

  static async bulkCreateContacts(rows: CreateContactRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/contacts/bulk', rows);
  }

  static async updateContact(id: string, request: UpdateContactRequest): Promise<Contact> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: Contact }>(`/v1/contacts/${id}`, request));
  }

  /**
   * Delete a contact. Refused with a 409 when they are the company's only contact (`LastContact`)
   * or the contact on open quotes (`ContactHasOpenQuotes`) — see `getContactOpenQuotes`.
   */
  static async deleteContact(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/contacts/${id}`);
  }

  /** The open quotes (draft or sent) made out to a contact: what blocks deleting them. */
  static async getContactOpenQuotes(contactId: string): Promise<OpenQuotesResponse> {
    const client = this.getClient();
    return client.get<OpenQuotesResponse>(`/v1/contacts/${contactId}/open-quotes`);
  }

  // ============================================
  // TEMPLATES
  // ============================================

  static async listTemplates(options?: PaginationParams): Promise<QuoteTemplateListResponse> {
    const client = this.getClient();
    return client.get<QuoteTemplateListResponse>('/v1/quote-templates', toQueryParams(options));
  }

  static async getTemplate(): Promise<QuoteTemplate> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: QuoteTemplate }>('/v1/quote-template'));
  }

  static async getTemplateById(id: string): Promise<QuoteTemplate> {
    const client = this.getClient();
    return this.unwrap(await client.get<{ result: QuoteTemplate }>(`/v1/quote-templates/${id}`));
  }

  static async createTemplate(request: CreateQuoteTemplateRequest): Promise<QuoteTemplate> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: QuoteTemplate }>('/v1/quote-templates', request));
  }

  static async updateTemplate(id: string, request: UpdateQuoteTemplateRequest): Promise<QuoteTemplate> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: QuoteTemplate }>(`/v1/quote-templates/${id}`, request));
  }

  static async deleteTemplate(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/quote-templates/${id}`);
  }

  // ============================================
  // TYPES / CATEGORIES
  // ============================================

  static async listTypes(options?: ListTypesOptions): Promise<QuoteTypeListResponse> {
    const client = this.getClient();
    return client.get<QuoteTypeListResponse>('/v1/types', toQueryParams(options));
  }

  static async createType(request: CreateQuoteTypeRequest): Promise<QuoteType> {
    const client = this.getClient();
    return this.unwrap(await client.post<{ result: QuoteType }>('/v1/types', request));
  }

  static async bulkCreateTypes(rows: CreateQuoteTypeRequest[]): Promise<BulkImportResult> {
    return this.bulkImport('/v1/types/bulk', rows);
  }

  static async updateType(id: string, request: UpdateQuoteTypeRequest): Promise<QuoteType> {
    const client = this.getClient();
    return this.unwrap(await client.patch<{ result: QuoteType }>(`/v1/types/${id}`, request));
  }

  static async deleteType(id: string): Promise<SuccessResponse> {
    const client = this.getClient();
    return client.delete<SuccessResponse>(`/v1/types/${id}`);
  }

  // ============================================
  // CONVENIENCE
  // ============================================

  static async createAndSend(request: CreateAndSendRequest): Promise<CreateAndSendResponse> {
    const client = this.getClient();
    const { items, bundleItems, send, ...quoteFields } = request;

    const quote = this.unwrap(await client.post<{ result: Quote }>('/v1/quotes', quoteFields));

    if (items && items.length > 0) {
      await client.post<{ results: LineItem[] }>(`/v1/quotes/${quote.id}/items`, items);
    }

    if (bundleItems && bundleItems.length > 0) {
      await client.post<{ results: LineItem[] }>(`/v1/quotes/${quote.id}/items/bundle`, bundleItems);
    }

    const sendResponse = await client.post<{ result: Quote; message: string }>(`/v1/quotes/${quote.id}/send`, send);

    return {
      quote: sendResponse.result,
    };
  }
}
