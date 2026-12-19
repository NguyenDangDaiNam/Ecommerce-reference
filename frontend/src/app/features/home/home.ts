import { Component, signal, OnInit, inject } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../core/services/auth.service';
import { ProductService } from '../../shared/services/product.service';
import { CategoryService } from '../../shared/services/category.service';
import { CartService } from '../../core/services/cart.service';
import { UIService } from '../../core/services/ui.service';
import { Category, Product } from '../../core/models';
import { mediaUrl } from '../../core/utils/media-url';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule, RouterLink, FormsModule],
  templateUrl: './home.html',
  styleUrl: './home.scss'
})
export class HomeComponent implements OnInit {
  private authService = inject(AuthService);
  private productService = inject(ProductService);
  private categoryService = inject(CategoryService);
  private cartService = inject(CartService);
  private uiService = inject(UIService);
  private router = inject(Router);

  isLoggedIn = this.authService.isLoggedIn;
  currentUser = this.authService.currentUser;

  categories = signal<Category[]>([]);
  latestProducts = signal<Product[]>([]);
  loadingProducts = signal<boolean>(true);
  activeTab = signal<'all' | 'direct' | 'delivery'>('all');
  wishlistIds = signal<Set<number>>(new Set());

  heroSearch = '';
  heroProvince = '';
  readonly provinces = ['TP.HCM', 'Hà Nội', 'Đà Nẵng'];

  ngOnInit() {
    this.loadCategories();
    this.loadLatestProducts();
    this.loadWishlist();
  }

  private loadCategories() {
    this.categoryService.getCategories().subscribe({
      next: (cats) => {
        this.categories.set((cats || []).filter(c => !c.is_deleted));
      },
      error: () => {}
    });
  }

  private loadLatestProducts(transferMethod?: number) {
    this.loadingProducts.set(true);
    this.productService.getProductsPaged({
      page: 1,
      page_size: 12,
      transfer_method: transferMethod,
      sort_by: 'created_at'
    }).subscribe({
      next: (res) => {
        this.latestProducts.set(res.items || []);
        this.loadingProducts.set(false);
      },
      error: () => {
        this.loadingProducts.set(false);
      }
    });
  }

  private loadWishlist() {
    if (!this.authService.isLoggedIn()) return;
    this.productService.getWishlistIds().subscribe({
      next: (ids) => this.wishlistIds.set(new Set(ids || [])),
      error: () => {}
    });
  }

  selectTab(tab: 'all' | 'direct' | 'delivery') {
    this.activeTab.set(tab);
    if (tab === 'direct') {
      this.loadLatestProducts(2);
    } else if (tab === 'delivery') {
      this.loadLatestProducts(1);
    } else {
      this.loadLatestProducts(undefined);
    }
  }

  submitHeroSearch() {
    const queryParams: any = {};
    if (this.heroSearch.trim()) queryParams.search = this.heroSearch.trim();
    if (this.heroProvince) queryParams.province = this.heroProvince;
    this.router.navigate(['/shop'], { queryParams });
  }

  goToCategory(categoryId: number) {
    const queryParams: any = { category_id: categoryId };
    if (this.heroProvince) queryParams.province = this.heroProvince;
    this.router.navigate(['/shop'], { queryParams });
  }

  goToPostListing() {
    if (this.authService.isLoggedIn()) {
      this.router.navigate(['/seller/product-manage']);
    } else {
      const modal = document.getElementById('loginModal');
      if (modal) (window as any).bootstrap.Modal.getOrCreateInstance(modal).show();
    }
  }

  isWishlisted(productId: number): boolean {
    return this.wishlistIds().has(productId);
  }

  toggleWishlist(product: Product, event: Event) {
    event.preventDefault();
    event.stopPropagation();
    if (!this.authService.isLoggedIn()) {
      const modal = document.getElementById('loginModal');
      if (modal) (window as any).bootstrap.Modal.getOrCreateInstance(modal).show();
      return;
    }
    const pid = product.product_id;
    const current = new Set(this.wishlistIds());
    if (current.has(pid)) {
      this.productService.removeFromWishlist(pid).subscribe({
        next: () => {
          current.delete(pid);
          this.wishlistIds.set(current);
          this.uiService.showInfo('Đã bỏ khỏi mục đã lưu.');
        },
        error: () => {}
      });
    } else {
      this.productService.addToWishlist(pid).subscribe({
        next: () => {
          current.add(pid);
          this.wishlistIds.set(current);
          this.uiService.showSuccess('Đã lưu sản phẩm!');
        },
        error: () => {}
      });
    }
  }

  getProductImage(product: Product): string {
    const imgs = product.product_images || [];
    const primary = imgs.find(i => i.is_primary) || imgs[0];
    return mediaUrl(primary?.image_url || '', 'assets/images/placeholder.png');
  }

  getImageCount(product: Product): number {
    return (product.product_images || []).length;
  }

  isBoostActive(product: Product): boolean {
    if (!product.boost_type || !product.boost_expires_at) return false;
    return new Date(product.boost_expires_at).getTime() > Date.now();
  }

  isOwnProduct(product: Product): boolean {
    const uid = this.currentUser()?.user_id;
    return uid !== undefined && uid !== null && product.seller_id === uid;
  }

  addToCart(product: Product) {
    if (!this.authService.isLoggedIn()) {
      const modal = document.getElementById('loginModal');
      if (modal) (window as any).bootstrap.Modal.getOrCreateInstance(modal).show();
      return;
    }
    this.cartService.addToCart(product);
  }

  buyNow(product: Product) {
    if (!this.authService.isLoggedIn()) {
      const modal = document.getElementById('loginModal');
      if (modal) (window as any).bootstrap.Modal.getOrCreateInstance(modal).show();
      return;
    }
    if (product.quantity <= 0 || this.isOwnProduct(product)) return;
    this.router.navigate(['/customer/checkout'], {
      queryParams: { buyNow: product.product_id, qty: 1 }
    });
  }

  getCategoryIcon(name: string): string {
    const lower = (name || '').toLowerCase();
    if (lower.includes('điện tử')) return 'bi-laptop';
    if (lower.includes('gia dụng')) return 'bi-house-gear';
    if (lower.includes('trang trí')) return 'bi-lamp';
    if (lower.includes('quần áo')) return 'bi-person-standing-dress';
    if (lower.includes('thời trang')) return 'bi-bag-heart';
    if (lower.includes('phụ kiện')) return 'bi-watch';
    if (lower.includes('sách')) return 'bi-book';
    if (lower.includes('đồ chơi')) return 'bi-controller';
    return 'bi-grid';
  }

  getRelativeTime(dateStr?: string): string {
    if (!dateStr) return 'Mới đăng';
    const created = new Date(dateStr).getTime();
    if (!Number.isFinite(created)) return 'Mới đăng';
    const diffMs = Date.now() - created;
    const diffMin = Math.floor(diffMs / 60000);
    if (diffMin < 1) return 'Vừa đăng';
    if (diffMin < 60) return `${diffMin} phút trước`;
    const diffHour = Math.floor(diffMin / 60);
    if (diffHour < 24) return `${diffHour} giờ trước`;
    const diffDay = Math.floor(diffHour / 24);
    if (diffDay < 30) return `${diffDay} ngày trước`;
    return `${Math.floor(diffDay / 30)} tháng trước`;
  }
}
