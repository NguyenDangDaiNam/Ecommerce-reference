import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AdminService } from '../../../shared/services/admin.service';
import { UIService } from '../../../core/services/ui.service';
import { extractErrorMessage } from '../../../core/utils/api-error';

@Component({
  selector: 'app-admin-reconciliation',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './reconciliation.html',
  styleUrl: './reconciliation.scss'
})
export class AdminReconciliationComponent implements OnInit {
  private adminService = inject(AdminService);
  private uiService = inject(UIService);
  private cdr = inject(ChangeDetectorRef);

  filterMode: 'all' | 'pending' | 'overdue' | 'escrow' = 'all';
  isLoading = false;
  isExpiring = false;

  summary = {
    pending_unpaid_count: 0,
    overdue_count: 0,
    escrow_held_count: 0,
    escrow_held_amount: 0,
    reconciled_transactions_count: 0
  };
  orders: any[] = [];

  // Manual reconciliation modal
  selectedOrder: any = null;
  reconcileProviderTx = '';
  reconcileNote = '';
  isSubmittingReconcile = false;

  ngOnInit(): void {
    this.loadData();
  }

  setFilter(mode: 'all' | 'pending' | 'overdue' | 'escrow'): void {
    this.filterMode = mode;
    this.loadData();
  }

  loadData(): void {
    this.isLoading = true;
    this.adminService.getReconciliation(this.filterMode).subscribe({
      next: (res) => {
        this.summary = res.summary || this.summary;
        this.orders = res.orders || [];
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.isLoading = false;
        this.uiService.showError(extractErrorMessage(err, 'Không thể tải dữ liệu đối soát'));
        this.cdr.detectChanges();
      }
    });
  }

  expireOverdue(): void {
    if (this.isExpiring) return;
    this.isExpiring = true;
    this.adminService.expireOverdueOrders().subscribe({
      next: (res) => {
        this.isExpiring = false;
        this.uiService.showSuccess(res.message || 'Đã quét đơn quá hạn');
        this.loadData();
      },
      error: (err) => {
        this.isExpiring = false;
        this.uiService.showError(extractErrorMessage(err, 'Lỗi khi hủy đơn quá hạn'));
        this.cdr.detectChanges();
      }
    });
  }

  openReconcileModal(order: any): void {
    this.selectedOrder = order;
    this.reconcileProviderTx = `FT-MANUAL-${order.order_id}`;
    this.reconcileNote = `Đã kiểm tra sao kê ngân hàng khớp nội dung ${order.transfer_memo} và số tiền.`;
  }

  closeReconcileModal(): void {
    this.selectedOrder = null;
    this.reconcileProviderTx = '';
    this.reconcileNote = '';
  }

  submitManualReconcile(): void {
    if (!this.selectedOrder || !this.reconcileNote.trim() || this.isSubmittingReconcile) return;
    this.isSubmittingReconcile = true;
    this.adminService
      .confirmReconciliationPayment(this.selectedOrder.order_id, {
        provider_transaction_id: this.reconcileProviderTx.trim() || undefined,
        note: this.reconcileNote.trim()
      })
      .subscribe({
        next: (res) => {
          this.isSubmittingReconcile = false;
          this.uiService.showSuccess(res.message || 'Đối soát thủ công thành công');
          this.closeReconcileModal();
          this.loadData();
        },
        error: (err) => {
          this.isSubmittingReconcile = false;
          this.uiService.showError(extractErrorMessage(err, 'Lỗi đối soát thủ công'));
          this.cdr.detectChanges();
        }
      });
  }

  getOrderStatusLabel(status: number): string {
    const map: Record<number, string> = {
      0: 'Chờ xác nhận',
      1: 'Đã xác nhận',
      2: 'Đang giao',
      3: 'Đã giao',
      4: 'Đã hủy',
      5: 'Hoàn tất',
      6: 'Khiếu nại',
      7: 'Đã hoàn tiền'
    };
    return map[status] ?? `Status ${status}`;
  }

  getPaymentStatusBadge(status: number): { label: string; cls: string } {
    switch (status) {
      case 0:
        return { label: 'Chưa thanh toán', cls: 'bg-warning text-dark' };
      case 1:
        return { label: 'Escrow đang giữ', cls: 'bg-info text-dark' };
      case 2:
        return { label: 'Đã giải ngân Seller', cls: 'bg-success' };
      case 3:
        return { label: 'Đã hoàn tiền', cls: 'bg-secondary' };
      default:
        return { label: 'Không rõ', cls: 'bg-light text-dark' };
    }
  }
}
