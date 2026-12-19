import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { FormsModule, ReactiveFormsModule, FormBuilder, FormGroup, Validators } from '@angular/forms';
import { RouterModule } from '@angular/router';
import { environment } from '../../../../environments/environment';
import { UIService } from '../../../core/services/ui.service';
import { mediaUrl } from '../../../core/utils/media-url';
import {
  ListingPosition,
  SellerServicesService
} from '../../../shared/services/seller-services.service';

declare var bootstrap: any;

@Component({
  selector: 'app-product-manage',
  standalone: true,
  imports: [CommonModule, FormsModule, ReactiveFormsModule, RouterModule],
  templateUrl: './product-manage.html',
  styleUrl: './product-manage.scss'
})
export class ProductManageComponent implements OnInit {
  private http = inject(HttpClient);
  private fb = inject(FormBuilder);
  private uiService = inject(UIService);
  private servicesApi = inject(SellerServicesService);
  private cdr = inject(ChangeDetectorRef);
  private apiUrl = environment.apiUrl;

  Math = Math;

  products: any[] = [];
  categories: any[] = [];
  productForm!: FormGroup;
  selectedFiles: File[] = [];
  
  currentStatus = 0;
  currentPage = 1;
  pageSize = 5;
  totalItems: number = 0;

  showModal = false;
  isEditMode = false;
  editingProductId: number | null = null;
  isSubmitting = false;
  isUpdatingStatus = false;

  showConfirmModal = false;
  confirmProduct: any = null;
  confirmTargetStatus: number = 0;

  showRejectModal = false;
  currentRejectReason = '';

  // Wallet, Listing Positions & Boost Modal
  positionsByProduct = new Map<number, ListingPosition>();
  walletBalance = 0;
  isProStore = false;
  showBoostModal = false;
  boostTargetProduct: any = null;
  selectedBoostCode: 'push_1d' | 'push_3d' | 'push_7d' | 'priority_7d' = 'push_3d';
  boosting = false;

  readonly boostPackages = [
    { code: 'push_1d' as const, name: 'Đẩy tin 1 ngày', desc: 'Đưa tin lên nhóm đầu trong 24 giờ', basePrice: 5000, type: 1 },
    { code: 'push_3d' as const, name: 'Đẩy tin 3 ngày', desc: 'Giữ vị trí nổi bật liên tục 3 ngày', basePrice: 14000, type: 1 },
    { code: 'push_7d' as const, name: 'Đẩy tin 7 ngày', desc: 'Tối ưu lượt xem cả tuần', basePrice: 32000, type: 1 },
    { code: 'priority_7d' as const, name: 'Tin ưu tiên (Top đầu 7 ngày)', desc: 'Xếp trên tin đẩy thường kèm nhãn Ưu tiên', basePrice: 30000, type: 2 }
  ];

  readonly provinces = ['TP.HCM', 'Hà Nội', 'Đà Nẵng', 'Cần Thơ', 'Hải Phòng', 'Bình Dương', 'Đồng Nai'];
  readonly conditionOptions = [
    { value: '10', label: '10/10 – Như mới 100%' },
    { value: '9', label: '9/10 – Gần như mới' },
    { value: '8', label: '8/10 – Còn rất tốt' },
    { value: '7', label: '7/10 – Còn tốt' },
    { value: '6', label: '6/10 – Khá' },
    { value: '5', label: '5/10 – Trung bình' },
    { value: '4', label: '4/10 – Đã dùng nhiều' },
    { value: '3', label: '3/10 – Cũ' },
    { value: '2', label: '2/10 – Cũ nhiều' },
    { value: '1', label: '1/10 – Cần sửa chữa/phụ tùng' }
  ];

  ngOnInit() {
    this.initForm();
    this.loadProducts();
    this.loadCategories();
    this.loadPositionsAndWallet();
  }

  loadPositionsAndWallet() {
    this.servicesApi.getListingPositions().subscribe({
      next: (list) => {
        const map = new Map<number, ListingPosition>();
        for (const item of list || []) {
          map.set(item.product_id, item);
        }
        this.positionsByProduct = map;
        this.cdr.detectChanges();
      },
      error: () => {}
    });
    this.servicesApi.getMyWallet().subscribe({
      next: (w) => {
        this.walletBalance = w.balance || 0;
        this.isProStore = !!w.is_pro_store;
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  getPosition(productId: number): ListingPosition | undefined {
    return this.positionsByProduct.get(productId);
  }

  getPositionPercent(pos: ListingPosition): number {
    if (pos.total_in_group <= 1) return 100;
    const ratio = 1 - (pos.rank - 1) / pos.total_in_group;
    return Math.max(8, Math.round(ratio * 100));
  }

  getPositionBarClass(pos: ListingPosition): string {
    if (pos.page_number === 1) return 'bg-success';
    if (pos.page_number === 2) return 'bg-warning';
    return 'bg-danger';
  }

  isBoostActive(product: any): boolean {
    if (!product?.boost_type || product.boost_type === 0 || !product?.boost_expires_at) return false;
    return new Date(product.boost_expires_at).getTime() > Date.now();
  }

  openBoostModal(product: any) {
    this.boostTargetProduct = product;
    this.selectedBoostCode = 'push_3d';
    this.showBoostModal = true;
    this.loadPositionsAndWallet();
  }

  closeBoostModal() {
    this.showBoostModal = false;
    this.boostTargetProduct = null;
  }

  get selectedBoostPkg() {
    return this.boostPackages.find(b => b.code === this.selectedBoostCode) || this.boostPackages[0];
  }

  get boostBasePrice(): number {
    const raw = this.selectedBoostPkg.basePrice;
    return this.isProStore ? Math.round(raw * 0.8) : raw;
  }

  get boostVat(): number {
    return Math.round(this.boostBasePrice * 0.08);
  }

  get boostTotal(): number {
    return this.boostBasePrice + this.boostVat;
  }

  confirmBoost() {
    if (!this.boostTargetProduct || this.boosting) return;
    this.boosting = true;
    this.servicesApi.boostProduct(this.boostTargetProduct.product_id, this.selectedBoostCode).subscribe({
      next: (res) => {
        this.boosting = false;
        this.uiService.showSuccess(res.message);
        this.closeBoostModal();
        this.loadProducts();
        this.loadPositionsAndWallet();
      },
      error: (err) => {
        this.boosting = false;
        this.uiService.showError(err.error?.detail || 'Không thể đẩy tin lúc này.', 'Không đủ số dư / Lỗi');
        this.cdr.detectChanges();
      }
    });
  }

  initForm() {
    this.productForm = this.fb.group({
      title: ['', [Validators.required, Validators.maxLength(255)]],
      description: [''],
      category_id: ['', Validators.required],
      price: ['', [Validators.required, Validators.min(1)]],
      quantity: ['', [Validators.required, Validators.min(1)]],
      video_url: [''],
      weight_grams: [''],
      d: [''], r: [''], c: [''],
      condition_rating: ['8', [Validators.required, Validators.min(1), Validators.max(10)]],
      warranty_months: ['0', Validators.min(0)],
      transfer_method: ['1', Validators.required],
      pickup_province: ['TP.HCM']
    });
  }

  onNumericInput(event: any, controlName: string) {
    let rawValue = event.target.value.replace(/[^0-9]/g, '');
    this.productForm.patchValue({ [controlName]: rawValue }, { emitEvent: false });
    event.target.value = rawValue;
  }

  allowOnlyNumbers(event: KeyboardEvent): boolean {
    const charCode = (event.which) ? event.which : event.keyCode;
    if (charCode > 31 && (charCode < 48 || charCode > 57)) {
      event.preventDefault();
      return false;
    }
    return true;
  }

  onPriceInput(event: any) {
    const rawValue = event.target.value.replace(/\D/g, '');
    this.productForm.patchValue({ price: rawValue }, { emitEvent: false });
    event.target.value = rawValue ? parseInt(rawValue, 10).toLocaleString('vi-VN') : '';
  }

  get displayPrice(): string {
    const price = this.productForm.get('price')?.value;
    return price ? parseInt(price, 10).toLocaleString('vi-VN') : '';
  }

  loadProducts() {
    this.http.get<any[]>(`${this.apiUrl}/products/seller/my-products`).subscribe({
      next: (data) => {
        this.products = data;
        this.updateTotal();
        this.cdr.detectChanges();
      }
    });
  }

  loadCategories() {
    this.http.get<any[]>(`${this.apiUrl}/categories`).subscribe({
      next: (data) => {
        this.categories = data;
        this.cdr.detectChanges();
      }
    });
  }

  getPrimaryImage(product: any): string {
    const primaryImage = product.product_images?.find((img: any) => img.is_primary);
    const raw = primaryImage ? primaryImage.image_url : (product.product_images?.[0]?.image_url || '');
    return mediaUrl(raw, 'assets/placeholder.jpg');
  }

  get filteredProducts() {
    return this.products.filter(p => p.status === this.currentStatus);
  }

  get pagedProducts() {
    const start = (this.currentPage - 1) * this.pageSize;
    return this.filteredProducts.slice(start, start + this.pageSize);
  }

  get totalPages(): number {
    return Math.ceil(this.filteredProducts.length / this.pageSize) || 1;
  }

  get visiblePages(): number[] {
    const pages: number[] = [];
    const total = this.totalPages;
    const current = this.currentPage;

    let start = Math.max(1, current - 1);
    let end = Math.min(total, current + 1);

    if (current === 1) end = Math.min(total, 3);
    if (current === total) start = Math.max(1, total - 2);

    for (let i = start; i <= end; i++) {
      pages.push(i);
    }
    return pages;
  }

  goToPage(page: number) {
    if (page >= 1 && page <= this.totalPages) {
      this.currentPage = page;
    }
  }

  updateTotal() {
    this.totalItems = this.filteredProducts.length;
  }

  switchTab(s: number) {
    this.currentStatus = s;
    this.currentPage = 1;
    this.updateTotal();
    this.cdr.detectChanges();
  }

  getStatusBadge(status: number): { class: string, label: string } {
    switch (status) {
      case 0: return { class: 'custom-badge badge-warning', label: 'CHỜ DUYỆT' };
      case 1: return { class: 'custom-badge badge-success', label: 'ĐÃ DUYỆT' };
      case 2: return { class: 'custom-badge badge-danger', label: 'TỪ CHỐI' };
      case 3: return { class: 'custom-badge badge-secondary', label: 'ĐÃ THU HỒI' };
      default: return { class: 'custom-badge badge-secondary', label: 'KHÔNG RÕ' };
    }
  }

  viewRejectReason(product: any) {
    this.currentRejectReason = product.reject_reason || 'Quản trị viên không cung cấp lý do cụ thể.';
    this.showRejectModal = true;
  }

  closeRejectModal() {
    this.showRejectModal = false;
    this.currentRejectReason = '';
  }

  openModal(p?: any) {
    this.isEditMode = !!p;
    this.editingProductId = p ? p.product_id : null;
    this.isSubmitting = false;

    const fileInput = document.getElementById('fileUpload') as HTMLInputElement;
    if (fileInput) fileInput.value = ''; 

    if (p) {
      const patchData: any = {
        ...p,
        transfer_method: String(p.transfer_method ?? 1),
        condition_rating: String(p.condition_rating ?? 8),
        warranty_months: String(p.warranty_months ?? 0),
        pickup_province: p.pickup_province || ''
      };
      if (p.dimensions && typeof p.dimensions === 'string' && p.dimensions.includes('x')) {
        const parts = p.dimensions.split('x');
        patchData.d = parts[0];
        patchData.r = parts[1];
        patchData.c = parts[2];
      }
      this.productForm.patchValue(patchData);
    } else {
      this.productForm.reset({
        condition_rating: '8',
        warranty_months: '0',
        transfer_method: '1',
        pickup_province: 'TP.HCM'
      });
      this.selectedFiles = [];
    }
    this.showModal = true;
  }

  onFileSelected(event: any) {
    if (event.target.files.length > 0) this.selectedFiles = Array.from(event.target.files);
  }

  onSubmit() {
    if (this.productForm.invalid) {
      this.productForm.markAllAsTouched();
      this.uiService.showError('Vui lòng điền đầy đủ các thông tin bắt buộc.', 'Thiếu thông tin');
      return;
    }
    if (!this.isEditMode && this.selectedFiles.length === 0) {
      this.uiService.showError('Vui lòng chọn ít nhất 1 hình ảnh.', 'Thiếu hình ảnh');
      return;
    }

    this.isSubmitting = true;
    const formData = new FormData();
    const formValue = this.productForm.value;
    const dimensions = `${formValue.d || 0}x${formValue.r || 0}x${formValue.c || 0}`;

    Object.keys(formValue).forEach(key => {
      if (['d', 'r', 'c'].includes(key)) return;
      const val = formValue[key];
      if (val === null || val === undefined) return;
      const str = String(val).trim();
      if (key === 'weight_grams' && str === '') return;
      if (['video_url', 'description', 'pickup_province'].includes(key) && str === '') return;
      formData.append(key, str);
    });
    formData.append('dimensions', dimensions);
    this.selectedFiles.forEach(file => formData.append('files', file));

    const updatePayload: any = {
      title: formValue.title?.trim(),
      description: formValue.description?.trim() || null,
      category_id: Number(formValue.category_id),
      price: Number(formValue.price),
      quantity: Number(formValue.quantity),
      video_url: formValue.video_url?.trim() || null,
      weight_grams: formValue.weight_grams !== '' && formValue.weight_grams !== null ? Number(formValue.weight_grams) : null,
      dimensions,
      condition_rating: Number(formValue.condition_rating || 8),
      warranty_months: Number(formValue.warranty_months || 0),
      transfer_method: Number(formValue.transfer_method || 1),
      pickup_province: formValue.pickup_province?.trim() || null
    };

    const obs = this.isEditMode
      ? this.http.put(`${this.apiUrl}/products/${this.editingProductId}`, updatePayload)
      : this.http.post(`${this.apiUrl}/products`, formData, { responseType: 'text' }); 

    obs.subscribe({
      next: () => {
        // Lược bỏ Modal Success, chỉ Đóng form và Cập nhật bảng
        this.isSubmitting = false;
        this.closeModal();
        this.loadProducts();
      },
      error: (err) => {
        this.isSubmitting = false;
        // Bắt lỗi Parse Json từ Backend
        if (err.status === 200 || err.status === 201) {
          this.closeModal();
          this.loadProducts();
        } else {
          // Chỉ mở Error Alert nếu thực sự bị lỗi 400, 500
          this.uiService.showError(err.error?.detail || err.error?.message || err.message || 'Có lỗi xảy ra từ máy chủ', 'Thông báo');
          this.cdr.detectChanges();
        }
      }
    });
  }

  openConfirmModal(product: any, newStatus: number) {
    this.confirmProduct = product;
    this.confirmTargetStatus = newStatus;
    this.showConfirmModal = true;
  }

  closeConfirmModal() {
    this.showConfirmModal = false;
    this.confirmProduct = null;
  }

  confirmUpdateStatus() {
    if (!this.confirmProduct || this.isUpdatingStatus) return;
    this.isUpdatingStatus = true;
    
    this.http.patch(`${this.apiUrl}/products/${this.confirmProduct.product_id}/status`, { new_status: this.confirmTargetStatus }).subscribe({
      next: () => {
        this.isUpdatingStatus = false;
        this.closeConfirmModal();
        this.loadProducts();
      },
      error: () => {
        this.isUpdatingStatus = false;
        this.closeConfirmModal();
        this.uiService.showError('Không thể cập nhật lúc này', 'Lỗi');
        this.cdr.detectChanges();
      }
    });
  }

  closeModal() {
    this.showModal = false;
    this.isSubmitting = false;
  }
}