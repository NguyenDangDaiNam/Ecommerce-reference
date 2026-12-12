import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { OrderService } from '../../../shared/services/order.service';
import { UIService } from '../../../core/services/ui.service';
import { extractErrorMessage } from '../../../core/utils/api-error';
import { mediaUrl } from '../../../core/utils/media-url';

@Component({
  selector: 'app-dispute-manage',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './dispute-manage.html',
  styleUrl: './dispute-manage.scss'
})
export class DisputeManageComponent implements OnInit {
  private orderService = inject(OrderService);
  private uiService = inject(UIService);
  private cdr = inject(ChangeDetectorRef);

  statusFilter: number | null = 0; // Default: Pending
  disputes: any[] = [];
  isLoading = false;

  selectedDispute: any = null;
  resolutionNote = '';
  isSubmitting = false;

  ngOnInit(): void {
    this.loadDisputes();
  }

  setFilter(status: number | null): void {
    this.statusFilter = status;
    this.loadDisputes();
  }

  loadDisputes(): void {
    this.isLoading = true;
    this.orderService.getDisputes(this.statusFilter).subscribe({
      next: (data) => {
        this.disputes = data || [];
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.isLoading = false;
        this.uiService.showError(extractErrorMessage(err, 'Không thể tải danh sách khiếu nại'));
        this.cdr.detectChanges();
      }
    });
  }

  openDetail(dispute: any): void {
    this.selectedDispute = dispute;
    this.resolutionNote = dispute.resolution_note || '';
  }

  closeDetail(): void {
    this.selectedDispute = null;
    this.resolutionNote = '';
  }

  resolve(decisionStatus: 1 | 2): void {
    if (!this.selectedDispute || this.isSubmitting) return;
    if (!this.resolutionNote.trim()) {
      this.uiService.showError('Vui lòng nhập lý do/ghi chú quyết định xử lý khiếu nại.');
      return;
    }

    this.isSubmitting = true;
    this.orderService
      .resolveDispute(this.selectedDispute.dispute_id, {
        status: decisionStatus,
        resolution_note: this.resolutionNote.trim()
      })
      .subscribe({
        next: () => {
          this.isSubmitting = false;
          const msg =
            decisionStatus === 1
              ? 'Đã chấp nhận hoàn tiền cho Người mua, hoàn kho và trừ điểm uy tín Người bán.'
              : 'Đã từ chối khiếu nại và giải ngân tiền Escrow cho Người bán.';
          this.uiService.showSuccess(msg);
          this.closeDetail();
          this.loadDisputes();
        },
        error: (err) => {
          this.isSubmitting = false;
          this.uiService.showError(extractErrorMessage(err, 'Lỗi khi xử lý khiếu nại'));
          this.cdr.detectChanges();
        }
      });
  }

  getEvidenceUrl(url: string): string {
    return mediaUrl(url, 'assets/images/placeholder.png');
  }

  getStatusBadge(status: number): { label: string; cls: string } {
    switch (status) {
      case 0:
        return { label: 'Chờ phân xử', cls: 'bg-warning text-dark' };
      case 1:
        return { label: 'Đã hoàn tiền Buyer', cls: 'bg-danger' };
      case 2:
        return { label: 'Đã giải ngân Seller', cls: 'bg-success' };
      default:
        return { label: `Status ${status}`, cls: 'bg-secondary' };
    }
  }
}
