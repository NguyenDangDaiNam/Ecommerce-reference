import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { ProductService } from '../../../shared/services/product.service';
import { CartService } from '../../../core/services/cart.service';
import { UIService } from '../../../core/services/ui.service';
import { mediaUrl } from '../../../core/utils/media-url';

@Component({
  selector: 'app-wishlist',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './wishlist.html',
  styleUrl: './wishlist.scss'
})
export class WishlistComponent implements OnInit {
  private productService = inject(ProductService);
  private cartService = inject(CartService);
  private uiService = inject(UIService);
  private router = inject(Router);
  private cdr = inject(ChangeDetectorRef);

  items: any[] = [];
  isLoading = true;

  ngOnInit(): void {
    this.loadWishlist();
  }

  loadWishlist(): void {
    this.isLoading = true;
    this.productService.getWishlist().subscribe({
      next: (data) => {
        this.items = data || [];
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.isLoading = false;
        this.uiService.showError('Không thể tải danh sách yêu thích.');
        this.cdr.detectChanges();
      }
    });
  }

  remove(productId: number): void {
    this.productService.removeFromWishlist(productId).subscribe({
      next: () => {
        this.items = this.items.filter(i => i.product_id !== productId);
        this.uiService.showInfo('Đã bỏ khỏi danh sách yêu thích.');
        this.cdr.detectChanges();
      },
      error: () => this.uiService.showError('Không thể xóa sản phẩm khỏi yêu thích.')
    });
  }

  addToCart(product: any): void {
    this.cartService.addToCart(product);
  }

  buyNow(product: any): void {
    if (!product || product.quantity <= 0) return;
    this.router.navigate(['/customer/checkout'], {
      queryParams: { buyNow: product.product_id, qty: 1 }
    });
  }

  getThumb(product: any): string {
    const imgs = product?.product_images || [];
    const primary = imgs.find((i: any) => i.is_primary) || imgs[0];
    return mediaUrl(primary?.image_url || '', 'assets/images/placeholder.png');
  }
}
