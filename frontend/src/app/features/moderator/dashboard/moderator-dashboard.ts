import { Component, OnInit, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterModule } from '@angular/router';
import { ModeratorService } from '../../../shared/services/moderator.service';

@Component({
  selector: 'app-moderator-dashboard',
  standalone: true,
  imports: [CommonModule, RouterModule],
  templateUrl: './moderator-dashboard.html',
  styleUrl: './moderator-dashboard.scss'
})
export class ModeratorDashboardComponent implements OnInit {
  stats = {
    pending_products: 0,
    pending_reports: 0,
    pending_disputes: 0,
    manageable_users: 0,
    locked_users: 0
  };
  isLoading = false;

  constructor(
    private moderatorService: ModeratorService,
    private cdr: ChangeDetectorRef
  ) {}

  ngOnInit(): void {
    this.loadDashboard();
  }

  get totalTasks(): number {
    return this.stats.pending_products + this.stats.pending_reports + (this.stats.pending_disputes || 0);
  }

  loadDashboard(): void {
    this.isLoading = true;
    this.moderatorService.getStats().subscribe({
      next: (data) => {
        this.stats = data;
        this.isLoading = false;
        this.cdr.detectChanges();
      },
      error: (err) => {
        console.error('Error loading moderator stats:', err);
        this.isLoading = false;
        this.cdr.detectChanges();
      }
    });
  }
}
