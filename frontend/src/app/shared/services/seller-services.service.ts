import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';
import { Product } from '../../core/models';

export interface WalletTransactionItem {
  wallet_tx_id: number;
  tx_type: 'TOPUP' | 'BOOST' | 'STORE_PRO' | 'REFUND_MOD_REJECT';
  amount: number;
  vat_amount: number;
  balance_before: number;
  balance_after: number;
  status: number;
  reference_code?: string;
  description?: string;
  product_id?: number;
  created_at: string;
}

export interface WalletSummary {
  user_id: number;
  balance: number;
  is_pro_store: boolean;
  store_name?: string | null;
  store_description?: string | null;
  store_expires_at?: string | null;
  store_policies: string[];
  active_listing_count: number;
  listing_limit: number | null;
  transactions: WalletTransactionItem[];
}

export interface TopupResponse {
  wallet_tx_id: number;
  reference_code: string;
  amount: number;
  transfer_memo: string;
  qr_url: string;
  bank_name: string;
  account_no: string;
  account_name: string;
  status: number;
}

export interface ListingPosition {
  product_id: number;
  rank: number;
  total_in_group: number;
  page_number: number;
  total_pages: number;
  category_name: string;
  province: string;
  boost_type: number;
  boost_expires_at?: string | null;
  expires_at?: string | null;
}

export interface PublicStoreInfo {
  seller_id: number;
  username: string;
  full_name: string;
  avatar_url?: string | null;
  trust_score: number;
  is_pro_store: boolean;
  store_name?: string | null;
  store_description?: string | null;
  store_policies: string[];
  created_at?: string | null;
  total_products: number;
  products: Product[];
}

@Injectable({
  providedIn: 'root'
})
export class SellerServicesService {
  private http = inject(HttpClient);
  private baseUrl = `${environment.apiUrl}/seller-services`;

  getMyWallet(): Observable<WalletSummary> {
    return this.http.get<WalletSummary>(`${this.baseUrl}/wallet/me`);
  }

  createTopup(amount: number): Observable<TopupResponse> {
    return this.http.post<TopupResponse>(`${this.baseUrl}/wallet/topup`, { amount });
  }

  confirmTopupDemo(referenceCode: string): Observable<{ message: string; balance: number; reference_code: string }> {
    return this.http.post<{ message: string; balance: number; reference_code: string }>(
      `${this.baseUrl}/wallet/topup/${referenceCode}/confirm-demo`,
      {}
    );
  }

  boostProduct(
    productId: number,
    packageCode: 'push_1d' | 'push_3d' | 'push_7d' | 'priority_7d'
  ): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/boost/${productId}`, { package_code: packageCode });
  }

  getListingPositions(): Observable<ListingPosition[]> {
    return this.http.get<ListingPosition[]>(`${this.baseUrl}/listing-positions`);
  }

  subscribeStore(payload: {
    plan_code: '1m' | '3m' | '6m';
    store_name: string;
    store_description?: string;
    store_policies: string[];
  }): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/store/subscribe`, payload);
  }

  updateStoreProfile(payload: {
    store_name: string;
    store_description?: string;
    store_policies: string[];
  }): Observable<any> {
    return this.http.put<any>(`${this.baseUrl}/store/profile`, payload);
  }

  getPublicStore(sellerId: number): Observable<PublicStoreInfo> {
    return this.http.get<PublicStoreInfo>(`${this.baseUrl}/store/${sellerId}`);
  }
}
