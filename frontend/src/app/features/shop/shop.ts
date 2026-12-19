import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule, Router, ActivatedRoute } from '@angular/router';
import { Subscription } from 'rxjs';
import { ProductService } from '../../shared/services/product.service';
import { CategoryService } from '../../shared/services/category.service';
import { Product, Category } from '../../core/models';
import { environment } from '../../../environments/environment';
import { CartService } from '../../core/services/cart.service';
import { UIService } from '../../core/services/ui.service';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-shop',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './shop.html',
  styleUrls: ['./shop.scss']
})
export class ShopComponent implements OnInit, OnDestroy {
  allProductsCount = 0;
  totalFiltered = 0;
  products: Product[] = [];
  categories: Category[] = [];
  categoryCounts: Record<number, number> = {};

  currentPage = 1;
  totalPages = 1;
  itemsPerPage = 12;
  loading = false;

  // Collapsible Advanced Search Panel
  showAdvancedFilters = false;

  // Filters & Sorting (server-side)
  searchQuery = '';
  selectedCategoryId: number | null = null;
  priceMin: number | null = null;
  priceMax: number | null = null;
  minCondition: number | null = null;
  minRating: number | null = null;
  selectedProvince = '';
  selectedTransferMethod: number | null = null;
  hasWarranty = false;
  sortBy = 'created_at';

  // Autocomplete, Zero-Result Recovery & Wishlist
  autocompleteSuggestions: any[] = [];
  showAutocomplete = false;
  private autocompleteTimer: any = null;
  zeroResultRecovery: { popular_queries: string[]; suggested_products: Product[] } | null = null;
  wishlistIds = new Set<number>();

  private routeSub?: Subscription;

  readonly provinces = ['TP.HCM', 'Hà Nội', 'Đà Nẵng'];
  readonly sortOptions = [
    { value: 'created_at', label: 'Mới đăng nhất' },
    { value: 'price_asc', label: 'Giá: Thấp → Cao' },
    { value: 'price_desc', label: 'Giá: Cao → Thấp' },
    { value: 'condition_desc', label: 'Độ mới cao nhất' },
    { value: 'rating', label: 'Đánh giá cao nhất' }
  ];

  private readonly chipsByCategoryName: Record<string, string[]> = {
    'Đồ điện tử': ['Laptop', 'iPhone', 'Loa', 'Máy ảnh'],
    'Đồ gia dụng': ['Tủ lạnh', 'Bếp điện'],
    'Trang trí': ['Sofa', 'Bể cá'],
    'Quần áo': ['Áo khoác'],
    'Phụ kiện': ['Giày', 'Tai nghe'],
    'Sách cũ': ['Dostoevsky', 'Sách']
  };
  private readonly defaultChips = ['Laptop', 'iPhone', 'Áo khoác', 'Giày', 'Tủ lạnh', 'Bếp điện'];

  constructor(
    private productService: ProductService,
    private categoryService: CategoryService,
    private cartService: CartService,
    private authService: AuthService,
    private cdr: ChangeDetectorRef,
    private router: Router,
    private route: ActivatedRoute,
    private uiService: UIService
  ) {}

  ngOnInit() {
    this.loadCategories();
    this.loadWishlistIds();

    // Sync filters with URL queryParams (from Header Mega-Menu, Header Search, Homepage)
    this.routeSub = this.route.queryParams.subscribe((params) => {
      const catParam = params['category_id'];
      this.selectedCategoryId = catParam !== undefined && catParam !== '' ? Number(catParam) : null;
      this.searchQuery = params['search'] || '';
      this.selectedProvince = params['province'] || '';
      const transferParam = params['transfer_method'];
      this.selectedTransferMethod = transferParam !== undefined && transferParam !== '' ? Number(transferParam) : null;
      this.fetchFilteredProducts(1);
    });
  }

  ngOnDestroy() {
    this.routeSub?.unsubscribe();
  }

  private loadCategories() {
    this.categoryService.getCategories().subscribe({
      next: (cats) => {
        this.categories = (cats || []).filter(c => !c.is_deleted);
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  private loadWishlistIds() {
    if (!this.authService.isLoggedIn()) {
      this.wishlistIds.clear();
      return;
    }
    this.productService.getWishlistIds().subscribe({
      next: (ids) => {
        this.wishlistIds = new Set(ids || []);
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  toggleAdvancedFilters() {
    this.showAdvancedFilters = !this.showAdvancedFilters;
  }

  get activeAdvancedCount(): number {
    let count = 0;
    if (this.priceMin !== null || this.priceMax !== null) count++;
    if (this.minCondition !== null) count++;
    if (this.selectedTransferMethod !== null) count++;
    if (this.minRating !== null) count++;
    if (this.hasWarranty) count++;
    return count;
  }

  applyPricePreset(min: number | null, max: number | null) {
    this.priceMin = min;
    this.priceMax = max;
    this.fetchFilteredProducts(1);
  }

  isWishlisted(productId: number): boolean {
    return this.wishlistIds.has(productId);
  }

  toggleWishlist(product: Product, event: Event) {
    event.stopPropagation();
    if (!this.authService.isLoggedIn()) {
      this.openLoginModal();
      return;
    }
    const pid = product.product_id;
    if (this.wishlistIds.has(pid)) {
      this.productService.removeFromWishlist(pid).subscribe({
        next: () => {
          this.wishlistIds.delete(pid);
          this.uiService.showInfo('Đã bỏ khỏi mục đã lưu.');
          this.cdr.detectChanges();
        },
        error: () => this.uiService.showError('Không thể cập nhật mục đã lưu.')
      });
    } else {
      this.productService.addToWishlist(pid).subscribe({
        next: () => {
          this.wishlistIds.add(pid);
          this.uiService.showSuccess('Đã lưu vào mục yêu thích!');
          this.cdr.detectChanges();
        },
        error: () => this.uiService.showError('Không thể lưu sản phẩm.')
      });
    }
  }

  get quickChips(): string[] {
    if (!this.selectedCategoryId) return this.defaultChips;
    const cat = this.categories.find(c => c.category_id === this.selectedCategoryId);
    return (cat && this.chipsByCategoryName[cat.name]) || this.defaultChips;
  }

  get selectedCategoryName(): string {
    if (!this.selectedCategoryId) return 'Tất cả sản phẩm';
    return this.categories.find(c => c.category_id === this.selectedCategoryId)?.name || 'Sản phẩm';
  }

  get hasActiveFilters(): boolean {
    return !!(
      this.searchQuery.trim() ||
      this.selectedCategoryId !== null ||
      this.priceMin !== null ||
      this.priceMax !== null ||
      this.minCondition !== null ||
      this.minRating !== null ||
      this.selectedProvince ||
      this.selectedTransferMethod !== null ||
      this.hasWarranty ||
      this.sortBy !== 'created_at'
    );
  }

  private applyPagedResult(res: {
    items: Product[];
    total: number;
    page: number;
    total_pages: number;
    category_counts: Record<number, number>;
  }) {
    this.products = res.items || [];
    this.totalFiltered = res.total ?? this.products.length;
    this.currentPage = res.page ?? 1;
    this.totalPages = res.total_pages ?? 1;
    this.categoryCounts = res.category_counts || {};
    this.allProductsCount = Object.values(this.categoryCounts).reduce((sum, n) => sum + Number(n || 0), 0);
    if (this.products.length === 0) {
      this.loadZeroResultRecovery();
    } else {
      this.zeroResultRecovery = null;
    }
  }

  private loadZeroResultRecovery() {
    this.productService.getZeroResultSuggestions(this.searchQuery.trim(), 8).subscribe({
      next: (res) => {
        this.zeroResultRecovery = {
          popular_queries: res.popular_queries || [],
          suggested_products: res.suggested_products || []
        };
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  onSearchInputChange(value: string) {
    const q = (value || '').trim();
    if (this.autocompleteTimer) {
      clearTimeout(this.autocompleteTimer);
    }
    if (q.length < 2) {
      this.autocompleteSuggestions = [];
      this.showAutocomplete = false;
      return;
    }
    this.autocompleteTimer = setTimeout(() => {
      this.productService.autocomplete(q, 6).subscribe({
        next: (items) => {
          this.autocompleteSuggestions = items || [];
          this.showAutocomplete = this.autocompleteSuggestions.length > 0;
          this.cdr.detectChanges();
        },
        error: () => {
          this.autocompleteSuggestions = [];
          this.showAutocomplete = false;
        }
      });
    }, 280);
  }

  hideAutocompleteSoon() {
    setTimeout(() => {
      this.showAutocomplete = false;
      this.cdr.detectChanges();
    }, 200);
  }

  selectSuggestion(item: any) {
    this.showAutocomplete = false;
    this.router.navigate(['/shop/product', item.slug || item.product_id]);
  }

  getSuggestionThumb(url: string | null): string {
    if (!url) return 'assets/images/placeholder.png';
    if (url.startsWith('http')) return url;
    const base = environment.imageBaseUrl.replace(/\/$/, '');
    return `${base}${url.startsWith('/') ? '' : '/'}${url}`;
  }

  fetchFilteredProducts(page: number = 1) {
    this.loading = true;
    this.productService.getProductsPaged({
      page,
      page_size: this.itemsPerPage,
      category_id: this.selectedCategoryId ?? undefined,
      search: this.searchQuery.trim() || undefined,
      min_price: this.priceMin ?? undefined,
      max_price: this.priceMax ?? undefined,
      min_condition: this.minCondition ?? undefined,
      min_rating: this.minRating ?? undefined,
      pickup_province: this.selectedProvince || undefined,
      transfer_method: this.selectedTransferMethod ?? undefined,
      has_warranty: this.hasWarranty || undefined,
      sort_by: this.sortBy
    }).subscribe({
      next: (res) => {
        this.applyPagedResult(res);
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        console.error('Lỗi lọc sản phẩm:', error);
        this.loading = false;
        this.uiService.showError('Không thể tải danh sách sản phẩm.');
        this.cdr.detectChanges();
      }
    });
  }

  onSearch() {
    this.showAutocomplete = false;
    this.fetchFilteredProducts(1);
  }

  applySuggestedKeyword(keyword: string) {
    this.searchQuery = keyword;
    this.selectedCategoryId = null;
    this.showAutocomplete = false;
    this.fetchFilteredProducts(1);
  }

  applyQuickChip(keyword: string) {
    this.searchQuery = this.searchQuery.trim().toLowerCase() === keyword.toLowerCase() ? '' : keyword;
    this.fetchFilteredProducts(1);
  }

  onCategoryChange(categoryId: number | null = null) {
    this.selectedCategoryId = categoryId;
    this.fetchFilteredProducts(1);
  }

  onFilterChange() {
    this.fetchFilteredProducts(1);
  }

  resetFilters() {
    this.searchQuery = '';
    this.selectedCategoryId = null;
    this.priceMin = null;
    this.priceMax = null;
    this.minCondition = null;
    this.minRating = null;
    this.selectedProvince = '';
    this.selectedTransferMethod = null;
    this.hasWarranty = false;
    this.sortBy = 'created_at';
    this.router.navigate(['/shop'], { queryParams: {} });
    this.fetchFilteredProducts(1);
  }

  onPageChange(page: number) {
    if (page >= 1 && page <= this.totalPages && page !== this.currentPage) {
      this.fetchFilteredProducts(page);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  }

  getPages(): number[] {
    const pages: number[] = [];
    const start = Math.max(1, this.currentPage - 2);
    const end = Math.min(this.totalPages, this.currentPage + 2);
    for (let i = start; i <= end; i++) {
      pages.push(i);
    }
    return pages;
  }

  getPrimaryImage(product: any): string {
    let path = '';
    const images = product.product_images || product.images || [];
    if (images.length > 0) {
      const primary = images.find((img: any) => img.is_primary) || images[0];
      path = primary.image_url || '';
    } else {
      path = product.image || '';
    }
    if (path && !path.startsWith('http')) {
      const base = environment.imageBaseUrl.replace(/\/$/, '');
      return `${base}${path.startsWith('/') ? '' : '/'}${path}`;
    }
    return path;
  }

  getImageCount(product: Product): number {
    return (product.product_images || []).length;
  }

  isBoostActive(product: Product): boolean {
    if (!product.boost_type || !product.boost_expires_at) return false;
    return new Date(product.boost_expires_at).getTime() > Date.now();
  }

  getRelativeTime(dateStr?: string): string {
    if (!dateStr) return 'Mới đăng';
    const created = new Date(dateStr).getTime();
    if (!Number.isFinite(created)) return 'Mới đăng';
    const diffMin = Math.floor((Date.now() - created) / 60000);
    if (diffMin < 1) return 'Vừa đăng';
    if (diffMin < 60) return `${diffMin} phút trước`;
    const diffHour = Math.floor(diffMin / 60);
    if (diffHour < 24) return `${diffHour} giờ trước`;
    const diffDay = Math.floor(diffHour / 24);
    if (diffDay < 30) return `${diffDay} ngày trước`;
    return `${Math.floor(diffDay / 30)} tháng trước`;
  }

  formatPrice(value: number | string): string {
    const price = typeof value === 'string' ? Number(value) : value;
    if (!Number.isFinite(price)) return '0 ₫';
    return price.toLocaleString('vi-VN', { style: 'currency', currency: 'VND' });
  }

  isOwnProduct(product: Product): boolean {
    const uid = this.authService.currentUser()?.user_id;
    return uid !== undefined && uid !== null && product.seller_id === uid;
  }

  addToCart(product: Product) {
    if (!this.authService.isLoggedIn()) {
      this.openLoginModal();
      return;
    }
    setTimeout(() => {
      this.cartService.addToCart(product);
    });
  }

  buyNow(product: Product) {
    if (!this.authService.isLoggedIn()) {
      this.openLoginModal();
      return;
    }
    if (product.quantity <= 0 || this.isOwnProduct(product)) return;
    this.router.navigate(['/customer/checkout'], {
      queryParams: { buyNow: product.product_id, qty: 1 }
    });
  }

  private openLoginModal() {
    const modalElement = document.getElementById('loginModal');
    if (modalElement) {
      const modal = (window as any).bootstrap.Modal.getOrCreateInstance(modalElement);
      modal.show();
    }
  }
}
