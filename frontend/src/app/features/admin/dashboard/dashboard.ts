import { Component, OnInit, ChangeDetectorRef, ViewChild, ElementRef, AfterViewInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { AdminService } from '../../../shared/services/admin.service';
import { RouterModule } from '@angular/router';
import Chart from 'chart.js/auto';

@Component({
  selector: 'app-admin-dashboard',
  standalone: true,
  imports: [CommonModule, RouterModule],
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss'
})
export class AdminDashboardComponent implements OnInit, AfterViewInit {
  @ViewChild('adminChart') adminChart!: ElementRef;

  stats: any = {
    total_users: 0,
    locked_users: 0,
    total_orders: 0,
    pending_products: 0,
    pending_reports: 0,
    total_revenue: 0,
    gmv: 0,
    platform_revenue: 0
  };
  isLoading = true;
  searchAnalytics: any = {
    total_searches: 0,
    zero_result_searches: 0,
    zero_result_rate: 0,
    top_queries: [],
    zero_result_queries: []
  };
  funnelKpi: any = {
    total_product_views: 0,
    total_searches: 0,
    total_wishlists: 0,
    active_cart_items: 0,
    total_orders: 0,
    paid_escrow_orders: 0,
    completed_orders: 0,
    disputed_orders: 0,
    conversion_rate: 0,
    completion_rate: 0,
    dispute_rate: 0
  };

  chartView: 'year' | 'month' = 'year';
  chartInstance: any;
  private chartPoints: any[] = [];

  constructor(
    private adminService: AdminService,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    this.loadStats();
  }

  ngAfterViewInit(): void {
    this.loadChart();
  }

  loadStats() {
    this.isLoading = true;
    this.adminService.getStats().subscribe({
      next: (data) => {
        this.stats = data;
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        console.error('Error loading stats:', err);
        this.isLoading = false;
        this.cdr.detectChanges();
      }
    });
    if (this.adminChart) {
      this.loadChart();
    }
    this.loadSearchAnalytics();
    this.loadFunnelKpi();
  }

  loadFunnelKpi() {
    this.adminService.getFunnelKpi().subscribe({
      next: (data) => {
        this.funnelKpi = data || this.funnelKpi;
        this.cdr.detectChanges();
      },
      error: (err) => console.error('Error loading funnel KPI:', err)
    });
  }

  loadSearchAnalytics() {
    this.adminService.getSearchAnalytics(8).subscribe({
      next: (data) => {
        this.searchAnalytics = data || this.searchAnalytics;
        this.cdr.detectChanges();
      },
      error: (err) => console.error('Error loading search analytics:', err)
    });
  }

  switchChartView(view: 'year' | 'month') {
    if (this.chartView === view) return;
    this.chartView = view;
    this.cdr.detectChanges();
    this.loadChart();
  }

  loadChart() {
    this.adminService.getRevenueChart(this.chartView).subscribe({
      next: (points) => {
        this.chartPoints = points || [];
        this.renderChart();
      },
      error: (err) => console.error('Error loading admin revenue chart:', err)
    });
  }

  private renderChart() {
    if (!this.adminChart?.nativeElement) return;
    const ctx = this.adminChart.nativeElement.getContext('2d');
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, 'rgba(13, 110, 253, 0.2)');
    gradient.addColorStop(1, 'rgba(13, 110, 253, 0)');

    const labels = this.chartPoints.map(p => p.label);
    const gmvData = this.chartPoints.map(p => Number(p.gmv || 0));
    const feeData = this.chartPoints.map(p => Number(p.revenue || 0));

    if (this.chartInstance) {
      this.chartInstance.destroy();
    }

    this.chartInstance = new Chart(ctx, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Tổng GMV (VND)',
            data: gmvData,
            borderColor: '#0d6efd',
            borderWidth: 3,
            pointBackgroundColor: '#ffffff',
            pointBorderColor: '#0d6efd',
            pointBorderWidth: 2,
            pointRadius: 4,
            fill: true,
            backgroundColor: gradient,
            tension: 0.35
          },
          {
            label: 'Doanh thu phí sàn (VND)',
            data: feeData,
            borderColor: '#198754',
            borderWidth: 2,
            pointBackgroundColor: '#ffffff',
            pointBorderColor: '#198754',
            pointBorderWidth: 2,
            pointRadius: 3,
            fill: false,
            tension: 0.35
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: true, position: 'top' }
        },
        scales: {
          y: {
            beginAtZero: true,
            grid: { color: '#f1f1f1' },
            ticks: { color: '#6c757d', font: { weight: 'bold' } }
          },
          x: {
            grid: { display: false },
            ticks: { color: '#6c757d', font: { weight: 'bold' } }
          }
        }
      }
    });
  }
}
