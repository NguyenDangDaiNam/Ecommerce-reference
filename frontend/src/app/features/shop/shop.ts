import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule, Router, NavigationEnd } from '@angular/router';
import { filter } from 'rxjs/operators';
import { ProductService } from '../../shared/services/product.service';
import { CategoryService } from '../../shared/services/category.service';
import { Product, Category } from '../../core/models';
import { environment } from '../../../environments/environment';
import { CartService } from '../../core/services/cart.service';
import { UIService } from '../../core/services/ui.service';
import { forkJoin } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-shop',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './shop.html',
  styleUrls: ['./shop.scss']
})
export class ShopComponent implements OnInit {
  allProductsCount = 0;
  products: Product[] = [];
  filteredProducts: Product[] = [];
  categories: Category[] = [];
  categoryCounts: Record<number, number> = {};

  currentPage = 1;
  totalPages = 1;
  itemsPerPage = 9;
  loading = false;

  // Filters & Sorting (server-side)
  searchQuery = '';
  selectedCategoryId: number | null = null;
  priceMin: number | null = null;
  priceMax: number | null = null;
  minCondition: number | null = null;
  selectedProvince = '';
  selectedTransferMethod: number | null = null;
  hasWarranty = false;
  sortBy = 'created_at';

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
    private uiService: UIService
  ) {
    this.router.events.pipe(
      filter(event => event instanceof NavigationEnd),
      filter(event => (event as NavigationEnd).urlAfterRedirects === '/shop')
    ).subscribe(() => {
      this.initialLoad();
    });
  }

  ngOnInit() {
    this.initialLoad();
  }

  get quickChips(): string[] {
    if (!this.selectedCategoryId) return this.defaultChips;
    const cat = this.categories.find(c => c.category_id === this.selectedCategoryId);
    return (cat && this.chipsByCategoryName[cat.name]) || this.defaultChips;
  }

  get hasActiveFilters(): boolean {
    return !!(
      this.searchQuery.trim() ||
      this.selectedCategoryId !== null ||
      this.priceMin !== null ||
      this.priceMax !== null ||
      this.minCondition !== null ||
      this.selectedProvince ||
      this.selectedTransferMethod !== null ||
      this.hasWarranty ||
      this.sortBy !== 'created_at'
    );
  }

  private initialLoad() {
    this.loading = true;
    forkJoin({
      categories: this.categoryService.getCategories(),
      products: this.productService.getProducts({ skip: 0, limit: 200, sort_by: this.sortBy })
    }).subscribe({
      next: (result) => {
        this.categories = result.categories.filter(c => !c.is_deleted);
        this.computeCategoryCounts(result.products);
        this.filteredProducts = result.products;
        this.totalPages = Math.max(1, Math.ceil(this.filteredProducts.length / this.itemsPerPage));
        this.currentPage = 1;
        this.updatePageProducts();
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: (error) => {
        console.error('Lỗi tải dữ liệu:', error);
        this.loading = false;
        this.uiService.showError('Không thể tải dữ liệu cửa hàng.');
      }
    });
  }

  private computeCategoryCounts(list: Product[]) {
    this.allProductsCount = list.length;
    this.categoryCounts = {};
    for (const product of list) {
      this.categoryCounts[product.category_id] = (this.categoryCounts[product.category_id] || 0) + 1;
    }
  }

  fetchFilteredProducts() {
    this.loading = true;
    this.productService.getProducts({
      skip: 0,
      limit: 200,
      category_id: this.selectedCategoryId ?? undefined,
      search: this.searchQuery.trim() || undefined,
      min_price: this.priceMin ?? undefined,
      max_price: this.priceMax ?? undefined,
      min_condition: this.minCondition ?? undefined,
      pickup_province: this.selectedProvince || undefined,
      transfer_method: this.selectedTransferMethod ?? undefined,
      has_warranty: this.hasWarranty || undefined,
      sort_by: this.sortBy
    }).subscribe({
      next: (list) => {
        this.filteredProducts = list;
        this.totalPages = Math.max(1, Math.ceil(this.filteredProducts.length / this.itemsPerPage));
        this.currentPage = 1;
        this.updatePageProducts();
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

  updatePageProducts() {
    const start = (this.currentPage - 1) * this.itemsPerPage;
    this.products = this.filteredProducts.slice(start, start + this.itemsPerPage);
  }

  onSearch() {
    this.fetchFilteredProducts();
  }

  applyQuickChip(keyword: string) {
    this.searchQuery = this.searchQuery.trim().toLowerCase() === keyword.toLowerCase() ? '' : keyword;
    this.fetchFilteredProducts();
  }

  onCategoryChange(categoryId: number | null = null) {
    this.selectedCategoryId = categoryId;
    this.fetchFilteredProducts();
  }

  onFilterChange() {
    this.fetchFilteredProducts();
  }

  resetFilters() {
    this.searchQuery = '';
    this.selectedCategoryId = null;
    this.priceMin = null;
    this.priceMax = null;
    this.minCondition = null;
    this.selectedProvince = '';
    this.selectedTransferMethod = null;
    this.hasWarranty = false;
    this.sortBy = 'created_at';
    this.fetchFilteredProducts();
  }

  onPageChange(page: number) {
    if (page >= 1 && page <= this.totalPages) {
      this.currentPage = page;
      this.updatePageProducts();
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
