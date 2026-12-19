import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule, ActivatedRoute } from '@angular/router';
import {
  SellerServicesService,
  TopupResponse,
  WalletSummary
} from '../../../shared/services/seller-services.service';
import { UIService } from '../../../core/services/ui.service';
import { AuthService } from '../../../core/services/auth.service';

@Component({
  selector: 'app-seller-services',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './seller-services.html',
  styleUrl: './seller-services.scss'
})
export class SellerServicesComponent implements OnInit {
  private servicesApi = inject(SellerServicesService);
  private uiService = inject(UIService);
  private authService = inject(AuthService);
  private route = inject(ActivatedRoute);
  private cdr = inject(ChangeDetectorRef);

  activeTab: 'wallet' | 'store' = 'wallet';
  loading = true;
  wallet: WalletSummary | null = null;

  // Top-up state
  readonly quickAmounts = [50000, 100000, 200000, 500000];
  topupAmount = 100000;
  creatingTopup = false;
  confirmingTopup = false;
  pendingTopup: TopupResponse | null = null;
  qrLoadFailed = false;

  // Store state
  readonly storePlans = [
    { code: '1m' as const, label: '1 tháng', price: 199000, note: 'Phù hợp dùng thử' },
    { code: '3m' as const, label: '3 tháng', price: 500000, note: 'Tiết kiệm ~16%' },
    { code: '6m' as const, label: '6 tháng', price: 900000, note: 'Tiết kiệm ~25%' }
  ];
  readonly policyOptions = [
    'Đổi trả trong 7 ngày',
    'Bảo hành cửa hàng',
    'Hỗ trợ thu cũ đổi mới',
    'Hỗ trợ vận chuyển',
    'Kiểm tra hàng trực tiếp'
  ];

  selectedPlan: '1m' | '3m' | '6m' = '1m';
  storeName = '';
  storeDescription = '';
  selectedPolicies: string[] = [];
  submittingStore = false;

  ngOnInit(): void {
    const tabParam = this.route.snapshot.queryParamMap.get('tab');
    if (tabParam === 'store') {
      this.activeTab = 'store';
    }
    this.loadWallet();
  }

  loadWallet(): void {
    this.loading = true;
    this.servicesApi.getMyWallet().subscribe({
      next: (data) => {
        this.wallet = data;
        if (!this.storeName && data.store_name) {
          this.storeName = data.store_name;
        }
        if (!this.storeDescription && data.store_description) {
          this.storeDescription = data.store_description;
        }
        if (data.store_policies?.length && this.selectedPolicies.length === 0) {
          this.selectedPolicies = [...data.store_policies];
        }
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.loading = false;
        this.uiService.showError(err.error?.detail || 'Không thể tải thông tin Ví OldShop.');
        this.cdr.detectChanges();
      }
    });
  }

  get currentUserId(): number | null {
    return this.authService.currentUser()?.user_id ?? null;
  }

  selectQuickAmount(amt: number): void {
    this.topupAmount = amt;
  }

  createTopupQR(): void {
    if (!this.topupAmount || this.topupAmount < 10000) {
      this.uiService.showError('Số tiền nạp tối thiểu là 10.000 đ.');
      return;
    }
    this.creatingTopup = true;
    this.qrLoadFailed = false;
    this.servicesApi.createTopup(this.topupAmount).subscribe({
      next: (res) => {
        this.pendingTopup = res;
        this.creatingTopup = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.creatingTopup = false;
        this.uiService.showError(err.error?.detail || 'Không thể tạo mã nạp tiền.');
        this.cdr.detectChanges();
      }
    });
  }

  confirmDemoTopup(): void {
    if (!this.pendingTopup) return;
    this.confirmingTopup = true;
    this.servicesApi.confirmTopupDemo(this.pendingTopup.reference_code).subscribe({
      next: (res) => {
        this.confirmingTopup = false;
        this.pendingTopup = null;
        this.uiService.showSuccess(res.message);
        this.loadWallet();
      },
      error: (err) => {
        this.confirmingTopup = false;
        this.uiService.showError(err.error?.detail || 'Không thể xác nhận nạp tiền.');
        this.cdr.detectChanges();
      }
    });
  }

  closeTopupModal(): void {
    this.pendingTopup = null;
  }

  getTxTypeLabel(txType: string): { label: string; badgeClass: string; sign: string } {
    switch (txType) {
      case 'TOPUP':
        return { label: 'Nạp ví', badgeClass: 'bg-success-subtle text-success', sign: '+' };
      case 'REFUND_MOD_REJECT':
        return { label: 'Hoàn phí duyệt tin', badgeClass: 'bg-info-subtle text-info-emphasis', sign: '+' };
      case 'BOOST':
        return { label: 'Đẩy tin', badgeClass: 'bg-warning-subtle text-warning-emphasis', sign: '-' };
      case 'STORE_PRO':
        return { label: 'Gói Cửa hàng', badgeClass: 'bg-primary-subtle text-primary', sign: '-' };
      default:
        return { label: txType, badgeClass: 'bg-light text-muted', sign: '' };
    }
  }

  get selectedPlanObj() {
    return this.storePlans.find(p => p.code === this.selectedPlan) || this.storePlans[0];
  }

  get selectedPlanVat(): number {
    return Math.round(this.selectedPlanObj.price * 0.08);
  }

  get selectedPlanTotal(): number {
    return this.selectedPlanObj.price + this.selectedPlanVat;
  }

  isPolicySelected(policy: string): boolean {
    return this.selectedPolicies.includes(policy);
  }

  togglePolicy(policy: string): void {
    if (this.isPolicySelected(policy)) {
      this.selectedPolicies = this.selectedPolicies.filter(p => p !== policy);
    } else {
      if (this.selectedPolicies.length >= 4) {
        this.uiService.showInfo('Bạn chỉ có thể chọn tối đa 4 chính sách cửa hàng.');
        return;
      }
      this.selectedPolicies.push(policy);
    }
  }

  submitStoreSubscription(): void {
    if (!this.storeName.trim() || this.storeName.trim().length < 2) {
      this.uiService.showError('Vui lòng nhập tên cửa hàng (tối thiểu 2 ký tự).');
      return;
    }
    this.submittingStore = true;
    this.servicesApi.subscribeStore({
      plan_code: this.selectedPlan,
      store_name: this.storeName.trim(),
      store_description: this.storeDescription.trim() || undefined,
      store_policies: this.selectedPolicies
    }).subscribe({
      next: (res) => {
        this.submittingStore = false;
        this.uiService.showSuccess(res.message);
        this.loadWallet();
      },
      error: (err) => {
        this.submittingStore = false;
        this.uiService.showError(err.error?.detail || 'Không thể đăng ký gói Cửa hàng.');
        this.cdr.detectChanges();
      }
    });
  }

  saveStoreProfileOnly(): void {
    if (!this.storeName.trim() || this.storeName.trim().length < 2) {
      this.uiService.showError('Vui lòng nhập tên cửa hàng (tối thiểu 2 ký tự).');
      return;
    }
    this.submittingStore = true;
    this.servicesApi.updateStoreProfile({
      store_name: this.storeName.trim(),
      store_description: this.storeDescription.trim() || undefined,
      store_policies: this.selectedPolicies
    }).subscribe({
      next: (res) => {
        this.submittingStore = false;
        this.uiService.showSuccess(res.message);
        this.loadWallet();
      },
      error: (err) => {
        this.submittingStore = false;
        this.uiService.showError(err.error?.detail || 'Không thể cập nhật thông tin cửa hàng.');
        this.cdr.detectChanges();
      }
    });
  }
}
