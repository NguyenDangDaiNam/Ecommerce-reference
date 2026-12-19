import { Injectable } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { Product } from '../../core/models';
import { environment } from '../../../environments/environment';

@Injectable({
  providedIn: 'root'
})
export class ProductService {
  private apiUrl = `${environment.apiUrl}/products`;

  constructor(
    private http: HttpClient
  ) {}

  getProducts(params?: {
    skip?: number;
    limit?: number;
    category_id?: number;
    search?: string;
    min_price?: number;
    max_price?: number;
    min_condition?: number;
    min_rating?: number;
    pickup_province?: string;
    transfer_method?: number;
    has_warranty?: boolean;
    sort_by?: string;
  }): Observable<Product[]> {
    let httpParams = new HttpParams();

    if (params) {
      if (params.skip !== undefined) httpParams = httpParams.set('skip', params.skip.toString());
      if (params.limit !== undefined) httpParams = httpParams.set('limit', params.limit.toString());
      if (params.category_id !== undefined) httpParams = httpParams.set('category_id', params.category_id.toString());
      if (params.search) httpParams = httpParams.set('search', params.search);
      if (params.min_price !== undefined) httpParams = httpParams.set('min_price', params.min_price.toString());
      if (params.max_price !== undefined) httpParams = httpParams.set('max_price', params.max_price.toString());
      if (params.min_condition !== undefined) httpParams = httpParams.set('min_condition', params.min_condition.toString());
      if (params.min_rating !== undefined) httpParams = httpParams.set('min_rating', params.min_rating.toString());
      if (params.pickup_province) httpParams = httpParams.set('pickup_province', params.pickup_province);
      if (params.transfer_method !== undefined) httpParams = httpParams.set('transfer_method', params.transfer_method.toString());
      if (params.has_warranty) httpParams = httpParams.set('has_warranty', 'true');
      if (params.sort_by) httpParams = httpParams.set('sort_by', params.sort_by);
    }

    const token = sessionStorage.getItem('token');
    const headers: any = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    return this.http.get<Product[]>(this.apiUrl, { params: httpParams, headers });
  }

  getProductsPaged(params?: {
    page?: number;
    page_size?: number;
    category_id?: number;
    search?: string;
    min_price?: number;
    max_price?: number;
    min_condition?: number;
    min_rating?: number;
    pickup_province?: string;
    transfer_method?: number;
    has_warranty?: boolean;
    sort_by?: string;
  }): Observable<{
    items: Product[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
    category_counts: Record<number, number>;
  }> {
    let httpParams = new HttpParams();
    if (params) {
      if (params.page !== undefined) httpParams = httpParams.set('page', params.page.toString());
      if (params.page_size !== undefined) httpParams = httpParams.set('page_size', params.page_size.toString());
      if (params.category_id !== undefined) httpParams = httpParams.set('category_id', params.category_id.toString());
      if (params.search) httpParams = httpParams.set('search', params.search);
      if (params.min_price !== undefined) httpParams = httpParams.set('min_price', params.min_price.toString());
      if (params.max_price !== undefined) httpParams = httpParams.set('max_price', params.max_price.toString());
      if (params.min_condition !== undefined) httpParams = httpParams.set('min_condition', params.min_condition.toString());
      if (params.min_rating !== undefined) httpParams = httpParams.set('min_rating', params.min_rating.toString());
      if (params.pickup_province) httpParams = httpParams.set('pickup_province', params.pickup_province);
      if (params.transfer_method !== undefined) httpParams = httpParams.set('transfer_method', params.transfer_method.toString());
      if (params.has_warranty) httpParams = httpParams.set('has_warranty', 'true');
      if (params.sort_by) httpParams = httpParams.set('sort_by', params.sort_by);
    }
    return this.http.get<any>(`${this.apiUrl}/paged`, { params: httpParams });
  }

  getProduct(id: number): Observable<Product> {
    const token = sessionStorage.getItem('token');
    const headers: any = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    return this.http.get<Product>(`${this.apiUrl}/${id}`, { headers });
  }

  getProductBySlug(slug: string): Observable<Product> {
    const token = sessionStorage.getItem('token');
    const headers: any = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return this.http.get<Product>(`${this.apiUrl}/by-slug/${encodeURIComponent(slug)}`, { headers });
  }

  createProduct(formData: FormData): Observable<Product> {
    return this.http.post<Product>(this.apiUrl, formData);
  }

  updateProduct(id: number, product: Partial<Product>): Observable<Product> {
    return this.http.put<Product>(`${this.apiUrl}/${id}`, product);
  }

  getProductsByStatus(status: number): Observable<Product[]> {
    const token = sessionStorage.getItem('token');
    const headers = { 'Authorization': `Bearer ${token}` };
    return this.http.get<Product[]>(`${this.apiUrl}/moderation/list`, { 
        params: { status: status.toString() }, 
        headers 
    });
  }

  updateProductStatus(productId: number, status: number, reason?: string): Observable<Product> {
    const token = sessionStorage.getItem('token');
    const headers = { 'Authorization': `Bearer ${token}` };
    const body: any = { new_status: status };
    if (reason) body.reject_reason = reason;
    return this.http.post<Product>(`${this.apiUrl}/${productId}/status`, body, { headers });
  }

  deleteProduct(id: number): Observable<void> {
    return this.http.delete<void>(`${this.apiUrl}/${id}`);
  }

  getMyProducts(params?: { skip?: number; limit?: number }): Observable<Product[]> {
    let httpParams = new HttpParams();
    if (params) {
      if (params.skip !== undefined) httpParams = httpParams.set('skip', params.skip.toString());
      if (params.limit !== undefined) httpParams = httpParams.set('limit', params.limit.toString());
    }

    const token = sessionStorage.getItem('token');
    const headers: any = {};
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    return this.http.get<Product[]>(`${this.apiUrl}/seller/my-products`, { params: httpParams, headers });
  }

  submitReview(productId: number, data: { rating: number, content: string, title?: string }): Observable<any> {
    const token = sessionStorage.getItem('token');
    const headers = { 'Authorization': `Bearer ${token}` };
    return this.http.post<any>(`${this.apiUrl}/${productId}/reviews`, data, { headers });
  }

  /** Report a listing, or one of its reviews when `review_id` is given. */
  submitReport(
    productId: number,
    data: { reason: string; description?: string; review_id?: number }
  ): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${productId}/reports`, data);
  }

  getReports(status?: number): Observable<any[]> {
    const params: any = {};
    if (status !== undefined) params.status_filter = status.toString();
    return this.http.get<any[]>(`${environment.apiUrl}/moderator/reports`, { params });
  }

  handleReport(reportId: number, dismiss: boolean): Observable<any> {
    return this.http.post<any>(
      `${environment.apiUrl}/moderator/reports/${reportId}/handle`,
      {},
      { params: { dismiss: String(dismiss) } }
    );
  }

  autocomplete(q: string, limit: number = 8): Observable<any[]> {
    return this.http.get<any[]>(`${this.apiUrl}/autocomplete`, {
      params: { q, limit: String(limit) }
    });
  }

  getZeroResultSuggestions(q: string = '', limit: number = 6): Observable<{
    query: string;
    popular_queries: string[];
    suggested_products: Product[];
  }> {
    return this.http.get<any>(`${this.apiUrl}/zero-result-suggestions`, {
      params: { q, limit: String(limit) }
    });
  }

  getQuestions(productId: number): Observable<any[]> {
    return this.http.get<any[]>(`${this.apiUrl}/${productId}/questions`);
  }

  askQuestion(productId: number, question_text: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${productId}/questions`, { question_text });
  }

  answerQuestion(productId: number, questionId: number, answer_text: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${productId}/questions/${questionId}/answer`, { answer_text });
  }

  replyToReview(reviewId: number, content: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/reviews/${reviewId}/replies`, { content });
  }

  getWishlistIds(): Observable<number[]> {
    return this.http.get<number[]>(`${environment.apiUrl}/users/me/wishlist/ids`);
  }

  getWishlist(): Observable<any[]> {
    return this.http.get<any[]>(`${environment.apiUrl}/users/me/wishlist`);
  }

  addToWishlist(productId: number): Observable<any> {
    return this.http.post<any>(`${environment.apiUrl}/users/me/wishlist/${productId}`, {});
  }

  removeFromWishlist(productId: number): Observable<void> {
    return this.http.delete<void>(`${environment.apiUrl}/users/me/wishlist/${productId}`);
  }
}