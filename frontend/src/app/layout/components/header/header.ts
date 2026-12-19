import { Component, ElementRef, HostListener, OnDestroy, OnInit, inject } from '@angular/core';
import { AsyncPipe, CommonModule } from '@angular/common';
import { RouterLink, Router } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { CartService } from '../../../core/services/cart.service';
import { AuthService } from '../../../core/services/auth.service';
import { CategoryService } from '../../../shared/services/category.service';
import { ProductService } from '../../../shared/services/product.service';
import { ChatService } from '../../../shared/services/chat.service';
import { Category } from '../../../core/models';
import { environment } from '../../../../environments/environment';

interface SubLinkItem {
  label: string;
  subCategoryId?: number;
  keyword?: string;
}

@Component({
  selector: 'app-header',
  standalone: true,
  imports: [CommonModule, RouterLink, FormsModule, AsyncPipe],
  templateUrl: './header.html',
  styleUrl: './header.scss'
})
export class HeaderComponent implements OnInit, OnDestroy {
  private cartService = inject(CartService);
  private authService = inject(AuthService);
  private categoryService = inject(CategoryService);
  private productService = inject(ProductService);
  private chatService = inject(ChatService);
  private router = inject(Router);
  private elementRef = inject(ElementRef);

  isLoggedIn = this.authService.isLoggedIn;
  user = this.authService.currentUser;
  cartCount$ = this.cartService.cartCount$;
  unreadChatCount$ = this.chatService.unreadCount$;
  private heartbeatTimer: any = null;

  // Category Mega-Menu
  categories: Category[] = [];
  isMegaMenuOpen = false;
  hoveredCategory: Category | null = null;

  // Header Search & Autocomplete
  headerSearchQuery = '';
  headerProvince = '';
  readonly provinces = ['TP.HCM', 'Hà Nội', 'Đà Nẵng'];
  headerSuggestions: any[] = [];
  showHeaderAutocomplete = false;
  private searchTimer: any = null;

  // Auth & Error Modal
  email = '';
  password = '';
  isErrorModalOpen = false;
  errorTitle = '';
  errorDescription = '';
  errorIcon = '';

  private readonly fallbackSubKeywords: Record<string, string[]> = {
    'Đồ điện tử': ['Điện thoại', 'Laptop', 'Tai nghe', 'Loa', 'Máy ảnh'],
    'Đồ gia dụng': ['Tủ lạnh', 'Bếp điện', 'Quạt', 'Đồ bếp'],
    'Trang trí': ['Sofa', 'Đèn trang trí', 'Bể cá', 'Bàn ghế'],
    'Quần áo': ['Áo khoác', 'Áo thun', 'Quần jean'],
    'Thời trang': ['Túi xách', 'Giày thể thao', 'Đồng hồ'],
    'Phụ kiện': ['Giày', 'Tai nghe', 'Ba lô', 'Ví da'],
    'Sách cũ': ['Tiểu thuyết', 'Sách kỹ năng', 'Truyện tranh'],
    'Đồ chơi': ['Mô hình', 'Lego', 'Đồ chơi trẻ em']
  };

  ngOnInit(): void {
    this.categoryService.getCategories().subscribe({
      next: (cats) => {
        this.categories = (cats || []).filter(c => !c.is_deleted);
        if (this.topLevelCategories.length > 0) {
          this.hoveredCategory = this.topLevelCategories[0];
        }
      },
      error: () => {}
    });

    this.pingChatHeartbeat();
    this.heartbeatTimer = setInterval(() => this.pingChatHeartbeat(), 45000);
  }

  ngOnDestroy(): void {
    if (this.heartbeatTimer) {
      clearInterval(this.heartbeatTimer);
      this.heartbeatTimer = null;
    }
  }

  private pingChatHeartbeat(): void {
    if (!this.authService.isLoggedIn()) {
      this.chatService.setUnreadCount(0);
      return;
    }
    this.chatService.heartbeat().subscribe({ error: () => {} });
  }

  get topLevelCategories(): Category[] {
    const parents = this.categories.filter(c => !c.parent_id);
    return parents.length > 0 ? parents : this.categories;
  }

  get roleId(): number | null {
    return this.authService.getUserRole();
  }

  get walletBalance(): number {
    return Number(this.user()?.balance || 0);
  }

  get userInitial(): string {
    const name = (this.user()?.full_name || this.user()?.username || 'U').trim();
    return name.charAt(0).toUpperCase();
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: MouseEvent): void {
    if (this.isMegaMenuOpen && !this.elementRef.nativeElement.contains(event.target)) {
      this.isMegaMenuOpen = false;
    }
  }

  toggleMegaMenu(event: Event): void {
    event.stopPropagation();
    this.isMegaMenuOpen = !this.isMegaMenuOpen;
    if (this.isMegaMenuOpen && !this.hoveredCategory && this.topLevelCategories.length > 0) {
      this.hoveredCategory = this.topLevelCategories[0];
    }
  }

  closeMegaMenu(): void {
    this.isMegaMenuOpen = false;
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

  getSubLinks(cat: Category): SubLinkItem[] {
    const children = this.categories.filter(c => c.parent_id === cat.category_id);
    if (children.length > 0) {
      return children.map(c => ({ label: c.name, subCategoryId: c.category_id }));
    }
    const keywords = this.fallbackSubKeywords[cat.name] || ['Sản phẩm mới đăng', 'Giá tốt hôm nay'];
    return keywords.map(k => ({ label: k, keyword: k }));
  }

  selectCategory(categoryId: number | null): void {
    this.isMegaMenuOpen = false;
    const queryParams: any = {};
    if (categoryId !== null) {
      queryParams.category_id = categoryId;
    }
    if (this.headerProvince) {
      queryParams.province = this.headerProvince;
    }
    this.router.navigate(['/shop'], { queryParams });
  }

  selectSubLink(parentCategoryId: number, sub: SubLinkItem): void {
    this.isMegaMenuOpen = false;
    const queryParams: any = {};
    if (sub.subCategoryId) {
      queryParams.category_id = sub.subCategoryId;
    } else {
      queryParams.category_id = parentCategoryId;
      if (sub.keyword && sub.keyword !== 'Sản phẩm mới đăng' && sub.keyword !== 'Giá tốt hôm nay') {
        queryParams.search = sub.keyword;
      }
    }
    if (this.headerProvince) {
      queryParams.province = this.headerProvince;
    }
    this.router.navigate(['/shop'], { queryParams });
  }

  onHeaderSearchChange(value: string): void {
    const q = (value || '').trim();
    if (this.searchTimer) {
      clearTimeout(this.searchTimer);
    }
    if (q.length < 2) {
      this.headerSuggestions = [];
      this.showHeaderAutocomplete = false;
      return;
    }
    this.searchTimer = setTimeout(() => {
      this.productService.autocomplete(q, 5).subscribe({
        next: (items) => {
          this.headerSuggestions = items || [];
          this.showHeaderAutocomplete = this.headerSuggestions.length > 0;
        },
        error: () => {
          this.headerSuggestions = [];
          this.showHeaderAutocomplete = false;
        }
      });
    }, 260);
  }

  hideHeaderAutocompleteSoon(): void {
    setTimeout(() => {
      this.showHeaderAutocomplete = false;
    }, 200);
  }

  submitHeaderSearch(): void {
    this.showHeaderAutocomplete = false;
    this.isMegaMenuOpen = false;
    const queryParams: any = {};
    const q = this.headerSearchQuery.trim();
    if (q) queryParams.search = q;
    if (this.headerProvince) queryParams.province = this.headerProvince;
    this.router.navigate(['/shop'], { queryParams });
  }

  goToSuggestion(item: any): void {
    this.showHeaderAutocomplete = false;
    this.router.navigate(['/shop/product', item.slug || item.product_id]);
  }

  getSuggestionThumb(url: string | null): string {
    if (!url) return 'assets/images/placeholder.png';
    if (url.startsWith('http')) return url;
    const base = environment.imageBaseUrl.replace(/\/$/, '');
    return `${base}${url.startsWith('/') ? '' : '/'}${url}`;
  }

  formatPrice(value: number | string): string {
    const price = typeof value === 'string' ? Number(value) : value;
    if (!Number.isFinite(price)) return '0 ₫';
    return price.toLocaleString('vi-VN', { style: 'currency', currency: 'VND' });
  }

  goToAuthRoute(route: string): void {
    if (this.authService.isLoggedIn()) {
      this.router.navigate([route]);
    } else {
      this.openLoginModal();
    }
  }

  goToCart(event: Event): void {
    event.preventDefault();
    this.goToAuthRoute('/customer/cart');
  }

  private openLoginModal(): void {
    const modal = document.getElementById('loginModal');
    if (modal) {
      (window as any).bootstrap.Modal.getOrCreateInstance(modal).show();
    }
  }

  login(): void {
    this.authService.login(this.email, this.password).subscribe({
      next: () => {
        document.getElementById('closeLoginModal')?.click();
        this.email = '';
        this.password = '';
      },
      error: (err: any) => {
        console.error('Login failed', err);
        document.getElementById('closeLoginModal')?.click();

        if (err.status === 401 && err.error?.detail === 'User account is inactive') {
          this.errorTitle = 'Account Restricted';
          this.errorDescription = 'Tài khoản của bạn đã bị vô hiệu hóa hoặc xóa. Vui lòng liên hệ bộ phận hỗ trợ để được trợ giúp.';
          this.errorIcon = 'bi-shield-lock-fill';
          this.isErrorModalOpen = true;
        } else {
          this.errorTitle = 'Đăng nhập thất bại';
          this.errorDescription = err.error?.detail || 'Email hoặc mật khẩu không hợp lệ. Vui lòng thử lại.';
          this.errorIcon = 'bi-exclamation-octagon-fill';
          this.isErrorModalOpen = true;
        }
      }
    });
  }

  logout(): void {
    this.authService.logout();
  }

  closeErrorModal(): void {
    this.isErrorModalOpen = false;
  }

  contactSupport(): void {
    this.closeErrorModal();
    this.router.navigate(['/contact']);
  }
}
