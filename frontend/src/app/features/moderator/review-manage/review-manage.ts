import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { ProductService } from '../../../shared/services/product.service';
import { ModeratorService } from '../../../shared/services/moderator.service';
import { UIService } from '../../../core/services/ui.service';
import { extractErrorMessage } from '../../../core/utils/api-error';

declare var bootstrap: any;

@Component({
  selector: 'app-review-manage',
  standalone: true,
  imports: [CommonModule, RouterModule, FormsModule],
  templateUrl: './review-manage.html',
  styleUrl: './review-manage.scss'
})
export class ReviewManageComponent implements OnInit {
  reports: any[] = [];
  isLoading = false;
  statusFilter: number | null = 0; // 0: Pending, 1: Resolved, 2: Dismissed, null: All

  selectedReport: any = null;
  actionType: 'ban_user' | null = null;
  actionReason = '';
  isActionLoading = false;

  constructor(
    private productService: ProductService,
    private moderatorService: ModeratorService,
    private uiService: UIService,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    this.loadReports();
  }

  switchFilter(status: number | null) {
    this.statusFilter = status;
    this.loadReports();
  }

  loadReports() {
    this.isLoading = true;
    const statusArg = this.statusFilter === null ? undefined : this.statusFilter;
    this.productService.getReports(statusArg).subscribe({
      next: (data: any[]) => {
        this.reports = data || [];
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err: any) => {
        this.uiService.showError(extractErrorMessage(err, 'Không thể tải danh sách báo cáo'));
        this.isLoading = false;
        this.cdr.detectChanges();
      }
    });
  }

  resolveReport(report: any, dismiss: boolean) {
    if (this.isActionLoading) return;
    const confirmText = dismiss
      ? 'Bỏ qua báo cáo này?'
      : report.review_id
        ? 'Xác nhận ẩn bình luận vi phạm này?'
        : 'Xác nhận gỡ sản phẩm vi phạm và trừ điểm uy tín người bán?';
    if (!confirm(confirmText)) return;

    this.isActionLoading = true;
    this.productService.handleReport(report.report_id, dismiss).subscribe({
      next: () => {
        this.isActionLoading = false;
        this.uiService.showSuccess(
          dismiss
            ? 'Đã bỏ qua báo cáo.'
            : report.review_id
              ? 'Đã ẩn bình luận vi phạm và ghi nhật ký.'
              : 'Đã gỡ sản phẩm vi phạm và trừ điểm uy tín người bán.'
        );
        this.loadReports();
      },
      error: (err: any) => {
        this.isActionLoading = false;
        this.uiService.showError(extractErrorMessage(err, 'Không thể xử lý báo cáo'));
        this.cdr.detectChanges();
      }
    });
  }

  getTargetUserId(report: any): number | null {
    return report.review_id ? (report.review?.buyer_id ?? null) : (report.product?.seller_id ?? null);
  }

  getTargetLabel(report: any): string {
    if (report.review_id) {
      return report.review?.reviewer?.full_name || `Người bình luận #${report.review?.buyer_id ?? '?'}`;
    }
    return `Người bán #${report.product?.seller_id ?? '?'}`;
  }

  getStatusBadge(status: number): { label: string; cls: string } {
    switch (status) {
      case 0: return { label: 'Chờ xử lý', cls: 'bg-warning text-dark' };
      case 1: return { label: 'Đã xử lý', cls: 'bg-success' };
      case 2: return { label: 'Đã bỏ qua', cls: 'bg-secondary' };
      default: return { label: 'Không rõ', cls: 'bg-secondary' };
    }
  }

  openBanModal(report: any) {
    this.selectedReport = report;
    this.actionType = 'ban_user';
    this.actionReason = '';
    const modalEl = document.getElementById('actionModal');
    if (modalEl) {
      bootstrap.Modal.getOrCreateInstance(modalEl).show();
    }
  }

  closeActionModal() {
    const modalEl = document.getElementById('actionModal');
    if (modalEl) {
      bootstrap.Modal.getOrCreateInstance(modalEl).hide();
    }
  }

  confirmAction() {
    if (!this.actionReason.trim() || !this.selectedReport) {
      this.uiService.showError('Vui lòng nhập lý do!');
      return;
    }
    const targetUserId = this.getTargetUserId(this.selectedReport);
    if (!targetUserId) {
      this.uiService.showError('Không xác định được tài khoản vi phạm.');
      return;
    }

    this.isActionLoading = true;
    this.moderatorService.banUser(targetUserId, this.actionReason.trim()).subscribe({
      next: () => {
        this.uiService.showSuccess('Đã khóa tài khoản vi phạm.');
        this.closeActionModal();
        this.isActionLoading = false;
        this.loadReports();
      },
      error: (err: any) => {
        this.uiService.showError(extractErrorMessage(err, 'Lỗi khi khóa tài khoản'));
        this.isActionLoading = false;
        this.cdr.detectChanges();
      }
    });
  }
}
