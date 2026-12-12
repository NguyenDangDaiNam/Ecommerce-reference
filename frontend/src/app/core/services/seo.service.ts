import { Injectable, inject } from '@angular/core';
import { DOCUMENT } from '@angular/common';
import { Meta, Title } from '@angular/platform-browser';

@Injectable({
  providedIn: 'root'
})
export class SeoService {
  private title = inject(Title);
  private meta = inject(Meta);
  private document = inject(DOCUMENT);

  private readonly jsonLdScriptId = 'oldshop-jsonld-schema';

  setPageMeta(opts: { title: string; description: string; canonicalPath?: string; image?: string }): void {
    this.title.setTitle(opts.title);
    this.meta.updateTag({ name: 'description', content: opts.description });
    this.meta.updateTag({ property: 'og:title', content: opts.title });
    this.meta.updateTag({ property: 'og:description', content: opts.description });
    this.meta.updateTag({ property: 'og:type', content: 'website' });
    if (opts.image) {
      this.meta.updateTag({ property: 'og:image', content: opts.image });
    }
    if (opts.canonicalPath) {
      this.setCanonical(`${window.location.origin}${opts.canonicalPath}`);
    }
  }

  setProductSeo(product: any, fullImageUrl: string): void {
    const slugOrId = product.slug || product.product_id;
    const canonicalUrl = `${window.location.origin}/shop/product/${slugOrId}`;
    const desc = (product.description || `Mua ${product.title} đồ cũ chất lượng, kiểm duyệt trên OldShop với bảo vệ Escrow.`).slice(0, 160);

    this.setPageMeta({
      title: `${product.title} | OldShop Chợ Đồ Cũ`,
      description: desc,
      canonicalPath: `/shop/product/${slugOrId}`,
      image: fullImageUrl
    });

    const schema: any = {
      '@context': 'https://schema.org',
      '@type': 'Product',
      name: product.title,
      description: desc,
      image: fullImageUrl ? [fullImageUrl] : [],
      url: canonicalUrl,
      itemCondition: 'https://schema.org/UsedCondition',
      offers: {
        '@type': 'Offer',
        priceCurrency: 'VND',
        price: Number(product.price || 0),
        availability:
          Number(product.quantity || 0) > 0
            ? 'https://schema.org/InStock'
            : 'https://schema.org/OutOfStock',
        url: canonicalUrl
      }
    };

    if (Number(product.review_count || 0) > 0 && Number(product.avg_rating || 0) > 0) {
      schema.aggregateRating = {
        '@type': 'AggregateRating',
        ratingValue: Number(product.avg_rating),
        reviewCount: Number(product.review_count)
      };
    }

    this.setJsonLd(schema);
  }

  setJsonLd(data: Record<string, any>): void {
    this.clearJsonLd();
    const script = this.document.createElement('script');
    script.id = this.jsonLdScriptId;
    script.type = 'application/ld+json';
    script.text = JSON.stringify(data);
    this.document.head.appendChild(script);
  }

  clearJsonLd(): void {
    const existing = this.document.getElementById(this.jsonLdScriptId);
    if (existing) {
      existing.remove();
    }
  }

  private setCanonical(url: string): void {
    let link = this.document.querySelector('link[rel="canonical"]') as HTMLLinkElement | null;
    if (!link) {
      link = this.document.createElement('link');
      link.setAttribute('rel', 'canonical');
      this.document.head.appendChild(link);
    }
    link.setAttribute('href', url);
  }
}
