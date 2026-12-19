import { Component, OnInit, inject, ChangeDetectorRef, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink, ActivatedRoute } from '@angular/router';
import { CartService, CartItem } from '../../../core/services/cart.service';
import { ContactService, ContactInfo } from '../../../shared/services/contact.service';
import { OrderService, PaymentMethod, OrderCreate } from '../../../shared/services/order.service';
import { ProductService } from '../../../shared/services/product.service';
import { AuthService } from '../../../core/services/auth.service';
import { UIService } from '../../../core/services/ui.service';
import { environment } from '../../../../environments/environment';
import { extractErrorMessage } from '../../../core/utils/api-error';
import { Subscription } from 'rxjs';

declare var paypal: any;

@Component({
  selector: 'app-checkout',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterLink],
  templateUrl: './checkout.html',
  styleUrls: ['./checkout.scss']
})
export class CheckoutComponent implements OnInit, OnDestroy {
  private cartService = inject(CartService);
  private contactService = inject(ContactService);
  private orderService = inject(OrderService);
  private productService = inject(ProductService);
  private authService = inject(AuthService);
  private uiService = inject(UIService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private cdr = inject(ChangeDetectorRef);

  // Data
  cartItems: CartItem[] = [];
  isBuyNowMode = false;
  addresses: ContactInfo[] = [];
  paymentMethods: PaymentMethod[] = [];
  imageBaseUrl = environment.imageBaseUrl;

  // Form State
  selectedAddressId: number | null = null;
  selectedProvince: string | null = null;
  selectedPaymentMethodId: number | null = null;
  // Ids from the payment_method seed table (database/03_seeds/payment_method/seed.sql).
  readonly PAYMENT = { COD: 1, PAYPAL: 4, VIETQR: 5 } as const;
  customAddress: string = '';
  customPhone: string = '';
  orderNotes: string = '';
  agreedPersonalData = true;

  // VietQR payment modal state
  vietqrInfo: any = null;
  showVietqrModal = false;
  vietqrImageError = false;
  vietqrCountdownText = '15:00';
  isSimulatingVietqr = false;
  isPaypalAvailable = false;
  private isOrderPlaced = false;
  private vietqrPollTimer: any = null;
  private vietqrCountdownTimer: any = null;

  
  // UI State
  isWaitingFraud = false;
  fraudCountdown = 0;
  fraudChallengeToken: string | null = null;
  isLoading = true;
  isSubmitting = false;
  isEditingContact = false;
  shippingFee = 0;
  shippingParcels: any[] = [];
  isEstimatingShipping = false;

  // --- THÊM STATE CHO VOUCHER ---
  voucherInput: string = '';
  appliedVoucher: any = null;
  discountAmount: number = 0;
  isCheckingVoucher: boolean = false;
  voucherError: string = '';

  private isPaypalInitialized = false;
  private subscriptions: Subscription = new Subscription();
  private lastCreatedOrderId: number = 0;

  ngOnInit(): void {
    this.isPaypalAvailable = typeof paypal !== 'undefined';
    this.loadData();
  }

  ngOnDestroy(): void {
    this.subscriptions.unsubscribe();
    this.stopVietqrTimers();
    this.isPaypalInitialized = false;
  }

  loadData(): void {
    this.isLoading = true;

    // 1. Giỏ hàng hoặc Chế độ Mua ngay (?buyNow=productId&qty=N)
    const buyNowId = Number(this.route.snapshot.queryParamMap.get('buyNow'));
    const buyNowQty = Math.max(1, Number(this.route.snapshot.queryParamMap.get('qty') || 1));

    if (buyNowId > 0) {
      this.isBuyNowMode = true;
      this.subscriptions.add(
        this.productService.getProduct(buyNowId).subscribe({
          next: (product) => {
            const safeQty = Math.min(buyNowQty, Math.max(1, product.quantity));
            this.cartItems = [{ product, quantity: safeQty }];
            this.refreshShippingEstimate();
            this.cdr.detectChanges();
          },
          error: () => {
            this.uiService.showError('Không tìm thấy sản phẩm để mua ngay.');
            this.router.navigate(['/shop']);
          }
        })
      );
    } else {
      this.subscriptions.add(
        this.cartService.cartItems$.subscribe(items => {
          this.cartItems = items;
          this.refreshShippingEstimate();
          if (items.length === 0 && !this.isLoading && !this.isOrderPlaced && !this.showVietqrModal) {
            this.router.navigate(['/customer/cart']);
          }
        })
      );
    }

    // 2. Địa chỉ
    this.subscriptions.add(
      this.contactService.getContactInfos().subscribe({
        next: (data) => {
          this.addresses = data;
          const defaultAddr = data.find(a => a.is_default) || data[0];
          if (defaultAddr) {
            this.selectedAddressId = defaultAddr.contact_id || null;
            this.selectedProvince = defaultAddr.province || null;
            this.customAddress = defaultAddr.address;
            this.customPhone = defaultAddr.phone_number;
            this.refreshShippingEstimate();
          }
        },
        error: () => this.uiService.showError('Không thể tải địa chỉ')
      })
    );

    // 3. Phương thức thanh toán (Khớp với ID render cứng)
    this.subscriptions.add(
      this.orderService.getPaymentMethods().subscribe({
        next: (data) => {
          this.paymentMethods = data;
          if (data.length > 0) {
            const cod = data.find(m => m.method_name.toUpperCase() === 'COD');
            if (cod && !this.isCodBlocked) {
              this.selectedPaymentMethodId = cod.payment_method_id;
            } else {
              const online =
                data.find(m => m.payment_method_id === this.PAYMENT.VIETQR) ||
                data.find(m => m.payment_method_id === this.PAYMENT.PAYPAL) ||
                data.find(m => m.is_online) ||
                data[0];
              this.selectedPaymentMethodId = online.payment_method_id;
            }
          }
          this.isLoading = false;
          this.cdr.detectChanges();

          // Nếu mặc định load ra là PayPal (ID 2)
          if (this.selectedPaymentMethodId === this.PAYMENT.PAYPAL) {
            this.initPayPalButton();
          }
        },
        error: () => {
          this.isLoading = false;
          this.uiService.showError('Lỗi tải phương thức thanh toán');
        }
      })
    );
  }

  get userTrustScore(): number {
    const score = this.authService.currentUser()?.trust_score;
    return score !== undefined && score !== null ? Number(score) : 100;
  }

  get isCodBlocked(): boolean {
    return this.userTrustScore < 50;
  }

  selectPaymentMethod(id: number): void {
    if (id === this.PAYMENT.COD && this.isCodBlocked) {
      this.uiService.showError('Điểm uy tín của bạn dưới 50 nên không thể dùng COD. Vui lòng chọn thanh toán trực tuyến.');
      return;
    }
    if (this.selectedPaymentMethodId === id) return;
    
    this.selectedPaymentMethodId = id;
    this.isPaypalInitialized = false; // Reset trạng thái mỗi khi chuyển

    // Clear container PayPal cũ để tránh lỗi render đè của SDK
    const container = document.getElementById('paypal-button-container');
    if (container) container.innerHTML = '';
    
    this.cdr.detectChanges();

    if (id === this.PAYMENT.PAYPAL) {
      // Dùng setTimeout để đảm bảo DOM đã render xong [style.display]
      setTimeout(() => this.initPayPalButton(), 0);
    }
  }

  isBanned = false;

  initPayPalButton(): void {
    if (this.isPaypalInitialized || typeof paypal === 'undefined' || this.selectedPaymentMethodId !== this.PAYMENT.PAYPAL) return;

    const container = document.getElementById('paypal-button-container');
    if (!container) return;

    paypal.Buttons({
      style: { layout: 'vertical', color: 'blue', shape: 'rect', label: 'pay' },
      createOrder: () => {
        // Chặn click nếu đang trong quá trình xử lý hoặc đang chờ fraud timer
        if (this.isSubmitting || this.isWaitingFraud) {
          return Promise.reject('Processing...');
        }
        
        this.isSubmitting = true;
        this.cdr.detectChanges();

        const tokenQuery = this.fraudChallengeToken
          ? `?fraud_token=${encodeURIComponent(this.fraudChallengeToken)}`
          : '';
        return fetch(`${environment.apiUrl}/orders/create-paypal-order${tokenQuery}`, {
          method: 'POST',
          headers: {
            'Authorization': `Bearer ${sessionStorage.getItem('token')}`,
            'Content-Type': 'application/json'
          },
          body: JSON.stringify(this.prepareOrderData())
        })
        .then(async res => {
          const data = await res.json();
          this.isSubmitting = false;

          // TRƯỜNG HỢP 1: BỊ CHẶN HOÀN TOÀN (403)
          if (res.status === 403) {
            this.isBanned = true;
            this.cdr.detectChanges();
            throw new Error('BANNED');
          }

          // TRƯỜNG HỢP 2: BẮT ĐỢI (429) — lưu server-signed fraud_token
          if (res.status === 429) {
            this.fraudChallengeToken = data.detail?.fraud_token || this.fraudChallengeToken;
            this.startFraudTimer(data.detail?.retry_after || 60);
            throw new Error('FRAUD_WAIT');
          }

          if (!res.ok) throw new Error(data.detail || 'Network error');

          this.fraudChallengeToken = null;
          // Lưu ID đơn hàng nội bộ để tí nữa dùng hàm Capture
          this.lastCreatedOrderId = data.internal_order_id;
          this.cdr.detectChanges();

          return data.paypal.id;
        })
        .catch(err => {
          this.isSubmitting = false;
          this.cdr.detectChanges();
          throw err;
        });
      },
      onApprove: (data: any) => {
        this.isLoading = true;
        this.cdr.detectChanges();

        this.orderService.capturePaypalOrder(this.lastCreatedOrderId, data.orderID).subscribe({
          next: (res) => {
            this.isLoading = false;
            this.uiService.showSuccess("Thanh toán thành công!", "Hoàn tất");
            if (!this.isBuyNowMode) {
              this.cartService.clearCart();
            }
            this.router.navigate(['/customer/my-orders']);
          },
          error: (err) => {
            this.isLoading = false;
            this.uiService.showError("Thanh toán thành công bên PayPal nhưng lỗi cập nhật hệ thống. Đừng lo!");
            this.cdr.detectChanges();
          }
        });
      },
      onError: (err: any) => {
        if (err.message === 'BANNED' || err.message === 'FRAUD_WAIT') {
          return;
        }
        this.uiService.showError("Giao dịch không thành công hoặc đã bị hủy.");
        console.error('PayPal Error:', err);
      }
    }).render('#paypal-button-container').then(() => {
      this.isPaypalInitialized = true;
    });
  }

  startFraudTimer(seconds: number) {
    this.isWaitingFraud = true;
    this.fraudCountdown = seconds;
    this.cdr.detectChanges();

    // Hiện thông báo Info cho user biết là đang kiểm tra
    this.uiService.showInfo(
      `Hệ thống cần ${seconds} giây để xác thực giao dịch an toàn. Vui lòng không đóng trang.`,
      "Đang kiểm tra bảo mật"
    );

    const interval = setInterval(() => {
      this.fraudCountdown--;
      this.cdr.detectChanges();

      if (this.fraudCountdown <= 0) {
        clearInterval(interval);
        this.isWaitingFraud = false;
        
        // Dùng showSuccess khi xác thực xong
        this.uiService.showSuccess(
          "Xác thực hoàn tất! Bây giờ bạn có thể nhấn Thanh toán lại.",
          "Sẵn sàng"
        );
        this.cdr.detectChanges();
      }
    }, 1000);
  }

  placeOrder(): void {
    if (!this.selectedAddressId || this.isSubmitting) return;
    if (!this.agreedPersonalData) {
      this.uiService.showError('Vui lòng đồng ý với Chính sách Escrow & Bảo vệ dữ liệu cá nhân (NĐ 13/2023) trước khi đặt hàng.');
      return;
    }
    
    this.isSubmitting = true;
    this.orderService.createOrder(this.prepareOrderData()).subscribe({
      next: (createdOrder: any) => {
        this.isOrderPlaced = true;
        if (!this.isBuyNowMode) {
          this.cartService.clearCart();
        }
        if (this.selectedPaymentMethodId === this.PAYMENT.VIETQR && createdOrder?.order_id) {
          this.isSubmitting = false;
          this.openVietqrModal(createdOrder.order_id);
          return;
        }
        this.uiService.showSuccess('Đặt hàng thành công!');
        this.router.navigate(['/customer/my-orders']);
      },
      error: (err) => {
        this.isOrderPlaced = false;
        this.isSubmitting = false;
        this.uiService.showError(extractErrorMessage(err, 'Lỗi đặt hàng'));
        this.cdr.detectChanges();
      }
    });
  }

  openVietqrModal(orderId: number): void {
    this.vietqrImageError = false;
    this.orderService.getVietQRInfo(orderId).subscribe({
      next: (info) => {
        this.vietqrInfo = info;
        this.showVietqrModal = true;
        this.startVietqrTimers(orderId);
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.uiService.showError(extractErrorMessage(err, 'Không thể tạo mã VietQR'));
        this.router.navigate(['/customer/my-orders']);
      }
    });
  }

  private startVietqrTimers(orderId: number): void {
    this.stopVietqrTimers();
    this.updateVietqrCountdown();
    this.vietqrCountdownTimer = setInterval(() => {
      this.updateVietqrCountdown();
      this.cdr.detectChanges();
    }, 1000);

    this.vietqrPollTimer = setInterval(() => {
      this.orderService.getVietQRInfo(orderId).subscribe({
        next: (info) => {
          this.vietqrInfo = info;
          if (info.payment_status >= 1) {
            this.stopVietqrTimers();
            this.showVietqrModal = false;
            this.uiService.showSuccess('Thanh toán VietQR đã được xác nhận! Tiền đang được giữ an toàn trong ví Escrow.');
            this.router.navigate(['/customer/my-orders']);
          }
          this.cdr.detectChanges();
        },
        error: () => {}
      });
    }, 3000);
  }

  private updateVietqrCountdown(): void {
    if (!this.vietqrInfo?.payment_expires_at) {
      this.vietqrCountdownText = '15:00';
      return;
    }
    const diffMs = new Date(this.vietqrInfo.payment_expires_at).getTime() - Date.now();
    if (diffMs <= 0) {
      this.vietqrCountdownText = '00:00';
      if (this.vietqrInfo) this.vietqrInfo.is_expired = true;
      return;
    }
    const totalSec = Math.floor(diffMs / 1000);
    const mm = String(Math.floor(totalSec / 60)).padStart(2, '0');
    const ss = String(totalSec % 60).padStart(2, '0');
    this.vietqrCountdownText = `${mm}:${ss}`;
  }

  private stopVietqrTimers(): void {
    if (this.vietqrPollTimer) {
      clearInterval(this.vietqrPollTimer);
      this.vietqrPollTimer = null;
    }
    if (this.vietqrCountdownTimer) {
      clearInterval(this.vietqrCountdownTimer);
      this.vietqrCountdownTimer = null;
    }
  }

  simulateVietqrPayment(): void {
    if (!this.vietqrInfo?.order_id || this.isSimulatingVietqr) return;
    this.isSimulatingVietqr = true;
    this.orderService.simulateVietQRPayment(this.vietqrInfo.order_id).subscribe({
      next: (res) => {
        this.isSimulatingVietqr = false;
        this.stopVietqrTimers();
        this.showVietqrModal = false;
        this.uiService.showSuccess(res.message || 'Thanh toán VietQR thành công!');
        this.router.navigate(['/customer/my-orders']);
      },
      error: (err) => {
        this.isSimulatingVietqr = false;
        this.uiService.showError(extractErrorMessage(err, 'Không thể mô phỏng thanh toán VietQR'));
        this.cdr.detectChanges();
      }
    });
  }

  copyText(value: string, label: string): void {
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(value).then(() => {
        this.uiService.showSuccess(`Đã sao chép ${label}`);
      });
    }
  }

  leaveVietqrForReconcile(): void {
    this.stopVietqrTimers();
    this.showVietqrModal = false;
    this.uiService.showInfo('Đơn hàng đang ở trạng thái Chờ thanh toán. Bạn có thể theo dõi ở mục Đơn hàng hoặc để Admin đối soát.');
    this.router.navigate(['/customer/my-orders']);
  }

  // --- API GỌI VOUCHER VÀ CẬP NHẬT ---
  applyVoucher() {
    if (!this.voucherInput.trim()) {
      this.voucherError = 'Vui lòng nhập mã giảm giá.';
      return;
    }

    this.isCheckingVoucher = true;
    this.voucherError = '';
    
    // Gọi API Check Voucher
    this.orderService.checkVoucher(this.voucherInput, this.getSubtotal()).subscribe({
      next: (res: any) => {
        this.appliedVoucher = res;
        this.discountAmount = res.calculated_discount;
        this.isCheckingVoucher = false;
        this.uiService.showSuccess(`Áp dụng mã thành công! Bạn được giảm ${this.discountAmount.toLocaleString('vi-VN')}đ`, 'Thành công');
        this.cdr.detectChanges();
      },
      error: (err: any) => {
        this.isCheckingVoucher = false;
        this.appliedVoucher = null;
        this.discountAmount = 0;
        this.voucherError = err.error?.detail || 'Mã giảm giá không hợp lệ.';
        this.cdr.detectChanges();
      }
    });
  }

  removeVoucher() {
    this.appliedVoucher = null;
    this.voucherInput = '';
    this.discountAmount = 0;
    this.voucherError = '';
    this.cdr.detectChanges();
  }

  // Cập nhật lại hàm lấy data gửi lên API
  private prepareOrderData(): any { // Dùng any để bypass lỗi thiếu field voucher_code nếu interface chưa update
    return {
      contact_id: this.selectedAddressId!,
      payment_method_id: this.selectedPaymentMethodId!,
      order_items: this.cartItems.map(item => ({
        product_id: item.product.product_id,
        quantity: item.quantity
      })),
      shipping_fee: this.shippingFee,
      shipping_province: this.selectedProvince,
      shipping_address: this.customAddress,
      phone_number: this.customPhone,
      notes: this.orderNotes,
      voucher_code: this.appliedVoucher ? this.appliedVoucher.code : null // Bổ sung mã Voucher
    };
  }

  refreshShippingEstimate(): void {
    if (!this.cartItems.length) {
      this.shippingFee = 0;
      this.shippingParcels = [];
      return;
    }
    this.isEstimatingShipping = true;
    this.orderService.estimateShipping({
      contact_id: this.selectedAddressId,
      shipping_province: this.selectedProvince,
      order_items: this.cartItems.map(item => ({
        product_id: item.product.product_id,
        quantity: item.quantity
      }))
    }).subscribe({
      next: (res) => {
        this.shippingFee = Number(res.total_shipping_fee || 0);
        this.shippingParcels = res.parcels || [];
        this.isEstimatingShipping = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.isEstimatingShipping = false;
        this.cdr.detectChanges();
      }
    });
  }

  selectAddress(addr: ContactInfo): void {
    this.selectedAddressId = addr.contact_id || null;
    this.selectedProvince = addr.province || null;
    this.customAddress = addr.address;
    this.customPhone = addr.phone_number;
    this.refreshShippingEstimate();
  }

  updateBuyNowQuantity(item: CartItem, delta: number): void {
    const maxQty = Math.max(1, Number(item.product.quantity || 1));
    const nextQty = Math.min(maxQty, Math.max(1, item.quantity + delta));
    if (nextQty === item.quantity) return;

    item.quantity = nextQty;
    this.refreshShippingEstimate();

    if (this.appliedVoucher?.code) {
      this.orderService.checkVoucher(this.appliedVoucher.code, this.getSubtotal()).subscribe({
        next: (res: any) => {
          this.appliedVoucher = res;
          this.discountAmount = res.calculated_discount;
          this.voucherError = '';
          this.cdr.detectChanges();
        },
        error: (err: any) => {
          this.appliedVoucher = null;
          this.discountAmount = 0;
          this.voucherError = err.error?.detail || 'Mã giảm giá không còn phù hợp với số lượng mới.';
          this.cdr.detectChanges();
        }
      });
    }
    this.cdr.detectChanges();
  }

  getSubtotal(): number {
    return this.cartItems.reduce((sum, item) => sum + Number(item.product.price) * item.quantity, 0);
  }

  getTotal(): number {
    // Trừ đi discountAmount (số tiền giảm)
    return Math.max(0, this.getSubtotal() + this.shippingFee - this.discountAmount);
  }
  getFullImageUrl(imageUrl: string | undefined | null): string {
    if (!imageUrl || imageUrl === '') {
      return 'assets/images/placeholder.png';
    }
    const base = this.imageBaseUrl ? this.imageBaseUrl.replace(/\/$/, '') : '';
    const path = imageUrl.replace(/^\//, '');
    return `${base}/${path}`;
  }
}