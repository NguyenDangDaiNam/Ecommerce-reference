import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { SeoService } from '../../core/services/seo.service';

export type PolicyTab = 'terms' | 'services' | 'protection' | 'privacy' | 'risk';

@Component({
  selector: 'app-policies',
  standalone: true,
  imports: [CommonModule, RouterLink],
  templateUrl: './policies.html',
  styleUrl: './policies.scss'
})
export class PoliciesComponent implements OnInit {
  private route = inject(ActivatedRoute);
  private seoService = inject(SeoService);

  activeTab: PolicyTab = 'terms';

  ngOnInit(): void {
    this.seoService.setPageMeta({
      title: 'Quy chế Sàn, Phí dịch vụ, Bảo vệ người mua & Dữ liệu cá nhân | OldShop',
      description: 'Quy chế hoạt động sàn đồ cũ OldShop tuân thủ Nghị định 52/2013, NĐ 85/2021, Luật BVQLNTD 2023, NĐ 13/2023, Luật Bảo vệ dữ liệu cá nhân 2025 và NĐ 117/2025.',
      canonicalPath: '/policies'
    });
    this.route.queryParamMap.subscribe(params => {
      const tab = params.get('tab');
      if (tab === 'escrow' || tab === 'protection') {
        this.activeTab = 'protection';
      } else if (tab === 'terms' || tab === 'services' || tab === 'privacy' || tab === 'risk') {
        this.activeTab = tab;
      }
    });
  }

  setTab(tab: PolicyTab): void {
    this.activeTab = tab;
  }
}
