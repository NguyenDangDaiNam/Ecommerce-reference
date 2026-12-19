import { Component, OnInit, OnDestroy, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { RouterModule, ActivatedRoute, Router } from '@angular/router';
import { Category, Product, ProductImage } from '../../../core/models';
import { environment } from '../../../../environments/environment';
import { ProductService } from '../../../shared/services/product.service';
import { CartService } from '../../../core/services/cart.service';
import { UIService } from '../../../core/services/ui.service';
import { AuthService } from '../../../core/services/auth.service';
import { CategoryService } from '../../../shared/services/category.service';
import { SeoService } from '../../../core/services/seo.service';
import { extractErrorMessage } from '../../../core/utils/api-error';
declare var bootstrap: any;

@Component({
  selector: 'app-product-detail',
  standalone: true,
  imports: [CommonModule, FormsModule, RouterModule],
  templateUrl: './product-detail.component.html',
  styleUrls: ['./product-detail.component.scss']
})
export class ProductDetailComponent implements OnInit, OnDestroy {
  product: any | null = null;
  primaryImage: ProductImage | null = null;
  secondaryImages: ProductImage[] = [];
  imageBaseUrl = environment.imageBaseUrl;
  categories: Category[] = [];
  
  constructor(
    private route: ActivatedRoute,
    private productService: ProductService,
    public cartService: CartService,
    private uiService: UIService,
    private cdr: ChangeDetectorRef,
    private authService: AuthService,
    private categoryService: CategoryService,
    private seoService: SeoService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.categoryService.getCategories().subscribe(cats => this.categories = cats);
    this.route.params.subscribe(params => {
      const idOrSlug = String(params['id'] || '').trim();
      if (idOrSlug) {
        this.loadProduct(idOrSlug);
      }
    });
  }

  ngOnDestroy(): void {
    this.seoService.clearJsonLd();
  }

  getCategoryName(id: number): string {
    const cat = this.categories.find(c => c.category_id === id);
    return cat ? cat.name : 'Đang tải...';
  }

  private loadProduct(idOrSlug: string): void {
    const isNumeric = /^\d+$/.test(idOrSlug);
    const req$ = isNumeric
      ? this.productService.getProduct(Number(idOrSlug))
      : this.productService.getProductBySlug(idOrSlug);

    req$.subscribe({
      next: (product) => {
        this.product = product;
        this.setImages();
        const thumbUrl = this.primaryImage?.image_url ? this.getFullImageUrl(this.primaryImage.image_url) : '';
        this.seoService.setProductSeo(product, thumbUrl);
        this.loadWishlistStatus(product.product_id);
        this.cdr.detectChanges();
      },
      error: (error) => {
        console.error('Error loading product details:', error);
        this.uiService.showError('Không thể tải thông tin sản phẩm.');
        this.cdr.detectChanges();
      }

    });
  }
  
  private setImages(): void {
    if (this.product?.product_images) {
      this.primaryImage = this.product.product_images.find((img: any) => img.is_primary) || null;
      this.secondaryImages = this.product.product_images.filter((img: any) => !img.is_primary);
    }
  }

  getFullImageUrl(imageUrl: string): string {
    if (!imageUrl) return 'data:image/svg+xml;charset=UTF-8,%3Csvg xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22 width%3D%22600%22 height%3D%22600%22 viewBox%3D%220 0 600 600%22%3E%3Crect width%3D%22600%22 height%3D%22600%22 fill%3D%22%23e9ecef%22%2F%3E%3Ctext x%3D%22300%22 y%3D%22285%22 font-family%3D%22Arial%2Csans-serif%22 font-size%3D%2248%22 fill%3D%22%236c757d%22 text-anchor%3D%22middle%22%3E%F0%9F%96%BC%3C%2Ftext%3E%3Ctext x%3D%22300%22 y%3D%22335%22 font-family%3D%22Arial%2Csans-serif%22 font-size%3D%2220%22 fill%3D%22%236c757d%22 text-anchor%3D%22middle%22%3EKh%C3%B4ng c%C3%B3 h%C3%ACnh%3C%2Ftext%3E%3C%2Fsvg%3E';
    const baseUrl = this.imageBaseUrl.replace(/\/$/, '');
    const path = imageUrl.startsWith('/') ? imageUrl : `/${imageUrl}`;
    return `${baseUrl}${path}`;
  }

  setPrimaryImage(image: ProductImage): void {
    this.primaryImage = image;
  }

  reportingType: 'product' | 'review' | null = null;
  reportingId: number | null = null;
  reportCategory: string = '';
  reportReason: string = '';
  isSubmittingReport = false;
  couponCode: string = '';

  readonly productReportReasons = [
    'Hàng giả, hàng nhái',
    'Lừa đảo',
    'Mô tả / hình ảnh không đúng thực tế',
    'Sản phẩm bị cấm bán',
    'Khác'
  ];
  readonly reviewReportReasons = [
    'Spam / quảng cáo',
    'Ngôn từ xúc phạm',
    'Nội dung sai sự thật',
    'Khác'
  ];

  get reportReasonOptions(): string[] {
    return this.reportingType === 'review' ? this.reviewReportReasons : this.productReportReasons;
  }

    applyCoupon(): void {
    if (!this.couponCode.trim()) {
      this.uiService.showError('Vui lòng nhập mã giảm giá!');
      return;
    }
    this.uiService.showModal({
      title: 'Mã giảm giá',
      message: `Đang kiểm tra mã: ${this.couponCode}. Tính năng này sẽ sớm ra mắt!`,
      type: 'info'
    });
  }
  selectedVoucher: string = '';
  selectedQuantity: number = 1;
  userRating: number = 5;
  commentText: string = '';
  visibleReviewCount: number = 5;

  // Wishlist & Public Q&A
  isWishlisted = false;
  questions: any[] = [];
  newQuestionText = '';
  isSubmittingQuestion = false;
  answerDrafts: Record<number, string> = {};
  answeringQuestionId: number | null = null;

  loadQuestions(productId: number): void {
    this.productService.getQuestions(productId).subscribe({
      next: (data) => {
        this.questions = data || [];
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  loadWishlistStatus(productId: number): void {
    if (!this.authService.isLoggedIn()) {
      this.isWishlisted = false;
      return;
    }
    this.productService.getWishlistIds().subscribe({
      next: (ids) => {
        this.isWishlisted = (ids || []).includes(productId);
        this.cdr.detectChanges();
      },
      error: () => {}
    });
  }

  toggleWishlist(): void {
    if (!this.product) return;
    if (!this.authService.isLoggedIn()) {
      const modalElement = document.getElementById('loginModal');
      if (modalElement) {
        (window as any).bootstrap.Modal.getOrCreateInstance(modalElement).show();
      }
      return;
    }
    const pid = this.product.product_id;
    if (this.isWishlisted) {
      this.productService.removeFromWishlist(pid).subscribe({
        next: () => {
          this.isWishlisted = false;
          this.uiService.showInfo('Đã bỏ khỏi danh sách yêu thích.');
          this.cdr.detectChanges();
        },
        error: () => this.uiService.showError('Không thể cập nhật danh sách yêu thích.')
      });
    } else {
      this.productService.addToWishlist(pid).subscribe({
        next: () => {
          this.isWishlisted = true;
          this.uiService.showSuccess('Đã lưu vào danh sách yêu thích!');
          this.cdr.detectChanges();
        },
        error: () => this.uiService.showError('Không thể lưu vào danh sách yêu thích.')
      });
    }
  }

  canAnswerQuestions(): boolean {
    return this.isOwnProduct() || this.authService.getUserRole() === 1;
  }

  submitQuestion(): void {
    if (!this.product) return;
    if (!this.authService.isLoggedIn()) {
      const modalElement = document.getElementById('loginModal');
      if (modalElement) {
        (window as any).bootstrap.Modal.getOrCreateInstance(modalElement).show();
      }
      return;
    }
    const text = this.newQuestionText.trim();
    if (text.length < 3 || this.isSubmittingQuestion) {
      this.uiService.showError('Câu hỏi phải có ít nhất 3 ký tự.');
      return;
    }
    this.isSubmittingQuestion = true;
    this.productService.askQuestion(this.product.product_id, text).subscribe({
      next: (created) => {
        this.isSubmittingQuestion = false;
        this.newQuestionText = '';
        this.questions = [created, ...this.questions];
        this.uiService.showSuccess('Đã gửi câu hỏi cho người bán!');
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.isSubmittingQuestion = false;
        this.uiService.showError(extractErrorMessage(err, 'Không thể gửi câu hỏi.'));
        this.cdr.detectChanges();
      }
    });
  }

  submitAnswer(questionId: number): void {
    if (!this.product) return;
    const text = (this.answerDrafts[questionId] || '').trim();
    if (text.length < 2 || this.answeringQuestionId === questionId) return;
    this.answeringQuestionId = questionId;
    this.productService.answerQuestion(this.product.product_id, questionId, text).subscribe({
      next: (updated) => {
        this.answeringQuestionId = null;
        this.answerDrafts[questionId] = '';
        this.questions = this.questions.map(q => (q.question_id === questionId ? updated : q));
        this.uiService.showSuccess('Đã trả lời câu hỏi của người mua!');
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.answeringQuestionId = null;
        this.uiService.showError(extractErrorMessage(err, 'Không thể gửi câu trả lời.'));
        this.cdr.detectChanges();
      }
    });
  }
  
  onVoucherSelect() {
    this.couponCode = this.selectedVoucher;
  }

  loadMoreReviews() {
    this.visibleReviewCount += 5;
  }

  submitReview() {
    if (!this.authService.isLoggedIn()) {
        const modalElement = document.getElementById('loginModal');
        if (modalElement) {
            const modal = (window as any).bootstrap.Modal.getOrCreateInstance(modalElement);
            modal.show();
        }
        return;
    }
    if (!this.commentText.trim()) {
      this.uiService.showError('Vui lòng nhập nội dung đánh giá!');
      return;
    }

    if (!this.product) return;

    this.productService.submitReview(this.product.product_id, {
        rating: this.userRating,
        content: this.commentText
    }).subscribe({
        next: () => {
            this.uiService.showSuccess('Cảm ơn bạn đã đánh giá!');
            this.commentText = '';
            this.loadProduct(this.product.product_id);
        },
        error: (err) => {
            this.uiService.showError(extractErrorMessage(err, 'Không thể gửi đánh giá lúc này.'), 'Không gửi được đánh giá');
        }
    });
  }

  confirmReport() {
    this.submitReport();
  }

  reportProduct(): void {
    this.openReportModal('product', this.product?.product_id || null);
  }

  reportReview(reviewId: number): void {
    this.openReportModal('review', reviewId);
  }

  private openReportModal(type: 'product' | 'review', id: number | null): void {
    if (!this.authService.isLoggedIn()) {
      const modalElement = document.getElementById('loginModal');
      if (modalElement) {
        (window as any).bootstrap.Modal.getOrCreateInstance(modalElement).show();
      }
      return;
    }
    this.reportingType = type;
    this.reportingId = id;
    this.reportCategory = '';
    this.reportReason = '';
    this.isSubmittingReport = false;
    const modalElement = document.getElementById('reportModal');
    if (modalElement) {
      bootstrap.Modal.getOrCreateInstance(modalElement).show();
    }
  }

  submitReport(): void {
    if (!this.reportCategory) {
      this.uiService.showError('Vui lòng chọn lý do báo cáo!');
      return;
    }
    if (!this.product || this.isSubmittingReport) return;

    this.isSubmittingReport = true;
    this.productService.submitReport(this.product.product_id, {
      reason: this.reportCategory,
      description: this.reportReason?.trim() || undefined,
      review_id: this.reportingType === 'review' && this.reportingId ? this.reportingId : undefined
    }).subscribe({
      next: () => {
        this.isSubmittingReport = false;
        this.hideReportModal();
        this.uiService.showSuccess('Báo cáo của bạn đã được gửi tới đội ngũ kiểm duyệt.');
      },
      error: (err) => {
        this.isSubmittingReport = false;
        this.hideReportModal();
        this.uiService.showError(extractErrorMessage(err, 'Không thể gửi báo cáo lúc này.'), 'Không gửi được báo cáo');
      }
    });
  }

  private hideReportModal(): void {
    const el = document.getElementById('reportModal');
    if (el) {
      bootstrap.Modal.getOrCreateInstance(el).hide();
    }
    this.reportCategory = '';
    this.reportReason = '';
  }

  // ---------- rating helpers (real data from the API, not hard-coded) ----------

  ratingStars(): Array<'full' | 'half' | 'empty'> {
    const avg = Number(this.product?.avg_rating || 0);
    return [1, 2, 3, 4, 5].map(i => (avg >= i ? 'full' : avg >= i - 0.5 ? 'half' : 'empty'));
  }

  estimatedShippingText(): string {
    if (!this.product) return '';
    if (this.product.transfer_method === 2) {
      return 'Miễn phí (Gặp trực tiếp kiểm hàng)';
    }
    const weight = Number(this.product.weight_grams || 500);
    const extraSteps = Math.ceil(Math.max(0, weight - 1000) / 500);
    const sameProv = Math.min(20000 + extraSteps * 5000, 150000);
    const interProv = Math.min(35000 + extraSteps * 5000, 150000);
    return `Nội tỉnh ${sameProv.toLocaleString('vi-VN')}đ · Liên tỉnh ${interProv.toLocaleString('vi-VN')}đ`;
  }

  get currentUserId(): number | null {
    return this.authService.currentUser()?.user_id ?? null;
  }

  isOwnProduct(): boolean {
    return !!this.product && this.currentUserId !== null && this.product.seller_id === this.currentUserId;
  }

  messageSeller(): void {
    if (!this.product) return;
    if (!this.authService.isLoggedIn()) {
      const modalEl = document.getElementById('loginModal');
      if (modalEl) {
        (window as any).bootstrap?.Modal.getOrCreateInstance(modalEl).show();
      }
      return;
    }
    this.router.navigate(['/messages'], {
      queryParams: {
        sellerId: this.product.seller_id,
        productId: this.product.product_id
      }
    });
  }

  replyDrafts: Record<number, string> = {};
  replyingReviewId: number | null = null;
  openReplyBoxIds = new Set<number>();

  canReplyToReview(review: any): boolean {
    if (!this.product || this.currentUserId === null) return false;
    return this.currentUserId === review.buyer_id || this.currentUserId === this.product.seller_id;
  }

  toggleReplyBox(reviewId: number): void {
    if (this.openReplyBoxIds.has(reviewId)) {
      this.openReplyBoxIds.delete(reviewId);
    } else {
      this.openReplyBoxIds.add(reviewId);
    }
  }

  submitReviewReply(review: any): void {
    const content = (this.replyDrafts[review.review_id] || '').trim();
    if (!content || this.replyingReviewId !== null) return;

    this.replyingReviewId = review.review_id;
    this.productService.replyToReview(review.review_id, content).subscribe({
      next: (reply) => {
        if (!Array.isArray(review.replies)) {
          review.replies = [];
        }
        review.replies.push(reply);
        this.replyDrafts[review.review_id] = '';
        this.replyingReviewId = null;
        this.uiService.showSuccess('Đã gửi phản hồi!');
        this.cdr.detectChanges();
      },
      error: (err) => {
        this.replyingReviewId = null;
        this.uiService.showError(extractErrorMessage(err, 'Không thể gửi phản hồi lúc này.'));
        this.cdr.detectChanges();
      }
    });
  }

  isOwnReview(review: any): boolean {
    return this.currentUserId !== null && review.buyer_id === this.currentUserId;
  }

  getValidReviews(): any[] {
    if (!this.product || !this.product.reviews) return [];
    return this.product.reviews.filter((r: any) => r.rating > 0);
  }

  changeQuantity(delta: number): void {
    if (!this.product) return;
    const next = this.selectedQuantity + delta;
    this.selectedQuantity = Math.max(1, Math.min(next, this.product.quantity || 1));
  }

  addToCart(): void {
    if (!this.product || this.isOwnProduct()) return;

    if (!this.authService.isLoggedIn()) {
      const modalElement = document.getElementById('loginModal');
      if (modalElement) {
        const modal = (window as any).bootstrap.Modal.getOrCreateInstance(modalElement);
        modal.show();
      }
      return;
    }
    this.cartService.addToCart(this.product, this.selectedQuantity);
  }

  buyNow(): void {
    if (!this.product || this.isOwnProduct() || this.product.quantity <= 0) return;

    if (!this.authService.isLoggedIn()) {
      const modalElement = document.getElementById('loginModal');
      if (modalElement) {
        const modal = (window as any).bootstrap.Modal.getOrCreateInstance(modalElement);
        modal.show();
      }
      return;
    }
    this.router.navigate(['/customer/checkout'], {
      queryParams: { buyNow: this.product.product_id, qty: this.selectedQuantity }
    });
  }

  canAddToCart(): boolean {
    if (!this.product || this.isOwnProduct()) return false;
    const inCart = this.cartService.getProductQuantityInCart(this.product.product_id);
    return this.product.quantity > 0 && inCart + this.selectedQuantity <= this.product.quantity;
  }
}
