import { Component, OnInit, inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { SeoService } from '../../core/services/seo.service';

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

  activeTab: 'terms' | 'escrow' | 'privacy' | 'risk' = 'terms';

  ngOnInit(): void {
    this.seoService.setPageMeta({
      title: 'Chính sách, Quy chế sàn & Bảo vệ dữ liệu (NĐ 13/2023) | OldShop',
      description: 'Quy chế hoạt động sàn TMĐT đồ cũ C2C OldShop, cơ chế ví đảm bảo Escrow, chính sách đổi trả và bảo vệ dữ liệu cá nhân theo Nghị định 13/2023/NĐ-CP.',
      canonicalPath: '/policies'
    });
    this.route.queryParamMap.subscribe(params => {
      const tab = params.get('tab');
      if (tab === 'terms' || tab === 'escrow' || tab === 'privacy' || tab === 'risk') {
        this.activeTab = tab;
      }
    });
  }
}
