import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { environment } from '../../../environments/environment';

export interface OrderItem {
  product_id: number;
  quantity: number;
}

export interface OrderCreate {
  contact_id: number;
  payment_method_id: number;
  order_items: OrderItem[];
  voucher_code?: string | null; // Thay đổi từ voucher_id sang voucher_code
  shipping_fee: number;
  shipping_address?: string;
  phone_number?: string;
  notes?: string;
}

export interface PaymentMethod {
  payment_method_id: number;
  method_name: string;
  is_online: boolean;
}

@Injectable({
  providedIn: 'root'
})
export class OrderService {
  private http = inject(HttpClient);
  private apiUrl = `${environment.apiUrl}/orders`;

  constructor() {}

  getPaymentMethods(): Observable<PaymentMethod[]> {
    return this.http.get<PaymentMethod[]>(`${this.apiUrl}/payment-methods`);
  }

  createOrder(order: OrderCreate): Observable<any> {
    return this.http.post<any>(this.apiUrl, order);
  }

  getOrders(): Observable<any[]> {
    return this.http.get<any[]>(this.apiUrl);
  }

  getOrderDetails(orderId: number): Observable<any> {
    return this.http.get<any>(`${this.apiUrl}/${orderId}`);
  }

  capturePaypalOrder(orderId: number, paypalOrderId: string): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${orderId}/capture-paypal`, {}, {
      params: { paypal_order_id: paypalOrderId }
    });
  }

  /**
   * Gọi API kiểm tra mã giảm giá (Voucher)
   */
  checkVoucher(code: string, orderAmount: number): Observable<any> {
    return this.http.get<any>(`${this.apiUrl}/check-voucher/${code}?order_amount=${orderAmount}`);
  }

  estimateShipping(payload: {
    contact_id?: number | null;
    shipping_province?: string | null;
    order_items: OrderItem[];
  }): Observable<{ total_shipping_fee: number; parcels: any[] }> {
    return this.http.post<{ total_shipping_fee: number; parcels: any[] }>(`${this.apiUrl}/estimate-shipping`, payload);
  }

  confirmReceived(orderId: number): Observable<any> {
    return this.http.put<any>(`${this.apiUrl}/${orderId}`, { order_status: 5 });
  }

  openDispute(orderId: number, payload: { reason: string; description?: string; evidence_urls?: string[] }): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${orderId}/disputes`, payload);
  }

  uploadDisputeEvidence(files: File[]): Observable<{ urls: string[] }> {
    const formData = new FormData();
    for (const file of files) {
      formData.append('files', file);
    }
    return this.http.post<{ urls: string[] }>(`${this.apiUrl}/disputes/upload-evidence`, formData);
  }

  getVietQRInfo(orderId: number): Observable<any> {
    return this.http.get<any>(`${this.apiUrl}/${orderId}/vietqr`);
  }

  simulateVietQRPayment(orderId: number): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/${orderId}/vietqr/simulate-payment`, {});
  }

  getDisputes(statusFilter?: number | null): Observable<any[]> {
    const params: Record<string, string> = {};
    if (statusFilter !== null && statusFilter !== undefined) {
      params['status_filter'] = String(statusFilter);
    }
    return this.http.get<any[]>(`${this.apiUrl}/disputes`, { params });
  }

  resolveDispute(disputeId: number, payload: { status: number; resolution_note?: string }): Observable<any> {
    return this.http.post<any>(`${this.apiUrl}/disputes/${disputeId}/resolve`, payload);
  }
}