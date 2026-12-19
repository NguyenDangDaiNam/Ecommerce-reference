import { Component, OnInit, inject, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, Router, RouterModule } from '@angular/router';
import { PublicStoreInfo, SellerServicesService } from '../../shared/services/seller-services.service';
import { AuthService } from '../../core/services/auth.service';
import { Product } from '../../core/models';
import { mediaUrl } from '../../core/utils/media-url';

@Component({
  selector: 'app-store-page',
  standalone: true,
  imports: [CommonModule, RouterModule],
  templateUrl: './store-page.html',
  styleUrl: './store-page.scss'
})
export class StorePageComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private servicesApi = inject(SellerServicesService);
  private authService = inject(AuthService);
  private cdr = inject(ChangeDetectorRef);

  loading = true;
  notFound = false;
  store: PublicStoreInfo | null = null;

  ngOnInit(): void {
    this.route.paramMap.subscribe((params) => {
      const id = Number(params.get('sellerId'));
      if (!id) {
        this.notFound = true;
        this.loading = false;
        return;
      }
      this.loadStore(id);
    });
  }

  private loadStore(sellerId: number): void {
    this.loading = true;
    this.notFound = false;
    this.servicesApi.getPublicStore(sellerId).subscribe({
      next: (data) => {
        this.store = data;
        this.loading = false;
        this.cdr.detectChanges();
      },
      error: () => {
        this.notFound = true;
        this.loading = false;
        this.cdr.detectChanges();
      }
    });
  }

  get displayName(): string {
    if (!this.store) return '';
    return this.store.is_pro_store && this.store.store_name
      ? this.store.store_name
      : this.store.full_name || this.store.username;
  }

  get initial(): string {
    return (this.displayName || 'C').trim().charAt(0).toUpperCase();
  }

  getProductImage(product: Product): string {
    const imgs = product.product_images || [];
    const primary = imgs.find(i => i.is_primary) || imgs[0];
    return mediaUrl(primary?.image_url || '', 'assets/images/placeholder.png');
  }

  isBoostActive(product: Product): boolean {
    if (!product.boost_type || !product.boost_expires_at) return false;
    return new Date(product.boost_expires_at).getTime() > Date.now();
  }

  get isOwnStore(): boolean {
    const uid = this.authService.currentUser()?.user_id;
    return !!(this.store && uid && this.store.seller_id === uid);
  }

  messageStore(): void {
    if (!this.store) return;
    if (!this.authService.isLoggedIn()) {
      const modal = document.getElementById('loginModal');
      if (modal) (window as any).bootstrap?.Modal.getOrCreateInstance(modal).show();
      return;
    }
    this.router.navigate(['/messages'], {
      queryParams: { sellerId: this.store.seller_id }
    });
  }
}
