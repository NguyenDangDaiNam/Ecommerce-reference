import { Component, OnInit, inject, signal, computed } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../../environments/environment';
import { UIService } from '../../../core/services/ui.service';
import { OrderService } from '../../../shared/services/order.service';
import { extractErrorMessage } from '../../../core/utils/api-error';
import { mediaUrl } from '../../../core/utils/media-url';

@Component({
  selector: 'app-my-orders',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './my-orders.html',
  styleUrl: './my-orders.scss'
})
export class MyOrdersComponent implements OnInit {
  private http = inject(HttpClient);
  private uiService = inject(UIService);
  private orderService = inject(OrderService);
  private apiUrl = `${environment.apiUrl}/orders`;

  orders = signal<any[]>([]);
  selectedOrder = signal<any>(null);
  showDetailModal = signal(false);

  // Dispute modal state
  showDisputeModal = signal(false);
  disputeOrderId = signal<number | null>(null);
  disputeReason = '';
  disputeDescription = '';
  isSubmittingDispute = signal(false);

  currentPage = signal(1);
  pageSize = 5;

  paginatedOrders = computed(() => {
    const start = (this.currentPage() - 1) * this.pageSize;
    return this.orders().slice(start, start + this.pageSize);
  });

  totalPages = computed(() => Math.max(1, Math.ceil(this.orders().length / this.pageSize)));

  readonly timelineSteps = [
    { status: 0, label: 'Đặt hàng', icon: 'bi-receipt' },
    { status: 1, label: 'Đã xác nhận', icon: 'bi-check2-circle' },
    { status: 2, label: 'Đang giao', icon: 'bi-truck' },
    { status: 3, label: 'Đã giao', icon: 'bi-box-seam' },
    { status: 5, label: 'Hoàn tất', icon: 'bi-patch-check-fill' }
  ];

  ngOnInit() {
    this.loadMyOrders();
  }

  loadMyOrders() {
    this.http.get<any[]>(this.apiUrl).subscribe({
      next: (data) => this.orders.set(data || []),
      error: () => this.uiService.showError('Không thể tải lịch sử đơn hàng', 'Lỗi')
    });
  }

  viewDetail(orderId: number) {
    this.http.get<any>(`${this.apiUrl}/${orderId}`).subscribe({
      next: (data) => {
        this.selectedOrder.set(data);
        this.showDetailModal.set(true);
      },
      error: () => this.uiService.showError('Lỗi lấy chi tiết đơn hàng', 'Lỗi')
    });
  }

  cancelOrder(orderId: number) {
    if (!confirm('Bạn có chắc chắn muốn hủy đơn hàng này không?')) return;
    this.http.put(`${this.apiUrl}/${orderId}`, { order_status: 4 }).subscribe({
      next: () => {
        this.uiService.showSuccess('Đã hủy đơn hàng và hoàn lại kho thành công.', 'Thông báo');
        this.loadMyOrders();
        if (this.selectedOrder()?.order_id === orderId) {
          this.viewDetail(orderId);
        }
      },
      error: (err) => {
        this.uiService.showError(extractErrorMessage(err, 'Lỗi hệ thống khi hủy đơn'), 'Lỗi');
      }
    });
  }

  confirmReceived(orderId: number) {
    if (!confirm('Xác nhận bạn đã nhận đúng hàng? Tiền sẽ được giải ngân cho người bán.')) return;
    this.orderService.confirmReceived(orderId).subscribe({
      next: () => {
        this.uiService.showSuccess('Đã xác nhận nhận hàng! Đơn hàng hoàn tất và tiền đã được giải ngân cho người bán.', 'Hoàn tất');
        this.loadMyOrders();
        if (this.selectedOrder()?.order_id === orderId) {
          this.viewDetail(orderId);
        }
      },
      error: (err) => {
        this.uiService.showError(extractErrorMessage(err, 'Không thể xác nhận đơn hàng'), 'Lỗi');
      }
    });
  }

  openDisputeModal(orderId: number) {
    this.disputeOrderId.set(orderId);
    this.disputeReason = '';
    this.disputeDescription = '';
    this.disputeEvidenceUrls = [];
    this.showDisputeModal.set(true);
  }

  closeDisputeModal() {
    this.showDisputeModal.set(false);
    this.disputeOrderId.set(null);
    this.disputeEvidenceUrls = [];
  }

  disputeEvidenceUrls: string[] = [];
  isUploadingEvidence = signal(false);

  onEvidenceFilesSelected(event: Event) {
    const input = event.target as HTMLInputElement;
    const files = Array.from(input.files || []);
    input.value = '';
    if (!files.length) return;

    const remaining = 4 - this.disputeEvidenceUrls.length;
    if (remaining <= 0) {
      this.uiService.showError('Tối đa 4 ảnh minh chứng.');
      return;
    }
    const batch = files.slice(0, remaining);
    this.isUploadingEvidence.set(true);
    this.orderService.uploadDisputeEvidence(batch).subscribe({
      next: (res) => {
        this.isUploadingEvidence.set(false);
        this.disputeEvidenceUrls = [...this.disputeEvidenceUrls, ...(res.urls || [])];
      },
      error: (err) => {
        this.isUploadingEvidence.set(false);
        this.uiService.showError(extractErrorMessage(err, 'Không thể tải ảnh minh chứng'), 'Lỗi');
      }
    });
  }

  removeEvidence(index: number) {
    this.disputeEvidenceUrls = this.disputeEvidenceUrls.filter((_, i) => i !== index);
  }

  getEvidenceUrl(url: string): string {
    return mediaUrl(url, 'assets/images/placeholder.png');
  }

  submitDispute() {
    const orderId = this.disputeOrderId();
    if (!orderId || !this.disputeReason.trim() || this.isSubmittingDispute() || this.isUploadingEvidence()) return;

    this.isSubmittingDispute.set(true);
    this.orderService.openDispute(orderId, {
      reason: this.disputeReason.trim(),
      description: this.disputeDescription.trim() || undefined,
      evidence_urls: this.disputeEvidenceUrls
    }).subscribe({
      next: () => {
        this.isSubmittingDispute.set(false);
        this.closeDisputeModal();
        this.uiService.showSuccess('Đã gửi khiếu nại. Tiền đơn hàng tiếp tục được tạm giữ cho đến khi kiểm duyệt viên xử lý.', 'Đã mở khiếu nại');
        this.loadMyOrders();
        if (this.selectedOrder()?.order_id === orderId) {
          this.viewDetail(orderId);
        }
      },
      error: (err) => {
        this.isSubmittingDispute.set(false);
        this.uiService.showError(extractErrorMessage(err, 'Không thể gửi khiếu nại'), 'Lỗi');
      }
    });
  }

  printInvoice() {
    window.print();
  }

  isStepDone(orderStatus: number, stepStatus: number): boolean {
    if (orderStatus === 4 || orderStatus === 6 || orderStatus === 7) return false;
    return orderStatus >= stepStatus;
  }

  getProductThumb(item: any): string {
    const imgs = item?.product?.product_images || [];
    const primary = imgs.find((i: any) => i.is_primary) || imgs[0];
    return mediaUrl(primary?.image_url || '', 'assets/images/placeholder.png');
  }

  getPaymentStatusInfo(status: number) {
    const map: Record<number, { label: string; class: string }> = {
      0: { label: 'Chưa thanh toán / COD', class: 'bg-secondary-subtle text-secondary-emphasis' },
      1: { label: 'OldShop đang giữ tiền (Escrow)', class: 'bg-info-subtle text-info-emphasis' },
      2: { label: 'Đã giải ngân cho người bán', class: 'bg-success-subtle text-success-emphasis' },
      3: { label: 'Đã hoàn tiền cho người mua', class: 'bg-warning-subtle text-warning-emphasis' }
    };
    return map[status] || map[0];
  }

  getStatusInfo(status: number) {
    const statusMap: Record<number, { label: string; class: string }> = {
      0: { label: 'Chờ xác nhận', class: 'bg-warning text-dark' },
      1: { label: 'Đã xác nhận', class: 'bg-info text-dark' },
      2: { label: 'Đang giao hàng', class: 'bg-primary' },
      3: { label: 'Đã giao', class: 'bg-success' },
      4: { label: 'Đã hủy', class: 'bg-danger' },
      5: { label: 'Hoàn tất', class: 'bg-success' },
      6: { label: 'Đang khiếu nại', class: 'bg-danger' },
      7: { label: 'Đã hoàn tiền', class: 'bg-dark' }
    };
    return statusMap[status] || { label: 'N/A', class: 'bg-secondary' };
  }

  setPage(page: number) {
    if (page >= 1 && page <= this.totalPages()) {
      this.currentPage.set(page);
    }
  }
}
