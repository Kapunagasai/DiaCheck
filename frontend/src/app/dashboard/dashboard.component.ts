import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ImageService } from '../services/image.service';
import { ReportService } from '../services/report.service';
import { AuthService } from '../services/auth.service';
import { ChatbotService } from '../services/chatbot.service';

@Component({
  selector: 'app-dashboard',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.scss']
})
export class DashboardComponent {
  user: any;
  recentReports: any[] = [];
  stats = {
    totalReports: 0,
    highRiskCount: 0,
    lastTestDate: null
  };
  constructor(
    private router: Router, 
    private imageService: ImageService, 
    private reportService: ReportService,
    private authService: AuthService,
    private chatbotService: ChatbotService
  ) {
    this.user = this.authService.getUser() || {};
    this.loadDashboardData();
  }

  loadDashboardData() {
    this.reportService.getReports().subscribe({
      next: (reports) => {
        // Take top 3 for dashboard
        this.recentReports = reports.slice(0, 3).map(r => ({
          id: r.id,
          date: r.created_at,
          prediction: r.prediction,
          probability: r.probability,
          glucose: r.glucose,
          bmi: r.bmi
        }));

        this.stats.totalReports = reports.length;
        this.stats.highRiskCount = reports.filter(r => r.probability > 0.5).length;
        this.stats.lastTestDate = reports[0]?.created_at || null;
      },
      error: (err) => {
        console.error('Error loading reports:', err);
        this.recentReports = [];
      }
    });
  }

  navigateToReports() {
    this.router.navigate(['/reports']);
  }

  navigateToTest() {
    this.router.navigate(['/reports']);
  }

  toggleChatbot() {
    this.chatbotService.toggleChatbot();
  }

  logout() {
    this.authService.logout().subscribe({
      next: () => this.router.navigate(['/home']),
      error: () => {
        this.authService.clearSession();
        this.router.navigate(['/home']);
      }
    });
  }

  getRiskLevelColor(probability: number): string {
    if (probability < 0.3) return '#28a745';
    if (probability < 0.6) return '#ffc107';
    return '#dc3545';
  }

  getRiskLevelText(probability: number): string {
    if (probability < 0.3) return 'Low Risk';
    if (probability < 0.6) return 'Medium Risk';
    return 'High Risk';
  }
}
