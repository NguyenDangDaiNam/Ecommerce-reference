import { Component, OnInit, inject, ViewChild, ElementRef, AfterViewInit, ChangeDetectorRef } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { environment } from '../../../../environments/environment';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import Chart from 'chart.js/auto';

@Component({
  selector: 'app-seller-dashboard',
  standalone: true,
  templateUrl: './dashboard.html',
  styleUrls: ['./dashboard.scss'],
  imports: [CommonModule, RouterModule]
})
export class SellerDashboardComponent implements OnInit, AfterViewInit {
  private http = inject(HttpClient);
  private apiUrl = environment.apiUrl;
  private cdr = inject(ChangeDetectorRef);

  @ViewChild('revenueChart') revenueChart!: ElementRef;

  stats = {
    totalProducts: 0,
    pendingProducts: 0,
    newOrders: 0,
    revenue: 0,
    releasedRevenue: 0,
    pendingRevenue: 0,
    rating: 0,
    reviewCount: 0
  };
  isLoading = true;

  quickActions = [
    { path: '/seller/product-manage', label: 'Quản lý Sản phẩm', desc: 'Thêm, sửa, xóa sản phẩm', icon: 'bi-box-seam-fill', color: 'text-primary', bg: 'bg-primary-light' },
    { path: '/seller/order-manage', label: 'Quản lý Đơn hàng', desc: 'Xử lý và giao hàng', icon: 'bi-cart-check-fill', color: 'text-success', bg: 'bg-success-light' }
  ];

  chartView: 'year' | 'month' = 'year';
  chartInstance: any;
  private chartPoints: any[] = [];

  ngOnInit() {
    this.loadDashboardData();
  }

  ngAfterViewInit() {
    this.loadChart();
  }

  loadDashboardData() {
    this.isLoading = true;
    this.http.get<any>(`${this.apiUrl}/users/seller/dashboard-stats`).subscribe({
      next: (res) => {
        this.stats = {
          totalProducts: res.totalProducts ?? 0,
          pendingProducts: res.pendingProducts ?? 0,
          newOrders: res.newOrders ?? 0,
          revenue: res.revenue ?? 0,
          releasedRevenue: res.releasedRevenue ?? 0,
          pendingRevenue: res.pendingRevenue ?? 0,
          rating: res.rating ?? 0,
          reviewCount: res.reviewCount ?? 0
        };
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        console.error('Lỗi load dữ liệu dashboard:', err);
        this.isLoading = false;
        this.cdr.detectChanges();
      }
    });
    if (this.revenueChart) {
      this.loadChart();
    }
  }

  switchChartView(view: 'year' | 'month') {
    if (this.chartView === view) return;
    this.chartView = view;
    this.cdr.detectChanges();
    this.loadChart();
  }

  loadChart() {
    this.http.get<any[]>(`${this.apiUrl}/users/seller/revenue-chart`, { params: { view: this.chartView } }).subscribe({
      next: (points) => {
        this.chartPoints = points || [];
        this.renderChart();
      },
      error: (err) => console.error('Lỗi load biểu đồ doanh thu:', err)
    });
  }

  private renderChart() {
    if (!this.revenueChart?.nativeElement) return;
    const ctx = this.revenueChart.nativeElement.getContext('2d');
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    gradient.addColorStop(0, 'rgba(66, 133, 244, 0.2)');
    gradient.addColorStop(1, 'rgba(66, 133, 244, 0)');

    const labels = this.chartPoints.map(p => p.label);
    const payoutData = this.chartPoints.map(p => Number(p.revenue || 0));

    if (this.chartInstance) {
      this.chartInstance.destroy();
    }

    this.chartInstance = new Chart(ctx, {
      type: 'line',
      data: {
        labels,
        datasets: [{
          label: 'Thực nhận sau phí sàn (VND)',
          data: payoutData,
          borderColor: '#4285F4',
          borderWidth: 3,
          pointBackgroundColor: '#ffffff',
          pointBorderColor: '#4285F4',
          pointBorderWidth: 2,
          pointRadius: 4,
          fill: true,
          backgroundColor: gradient,
          tension: 0.35
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: true, position: 'top' } },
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
