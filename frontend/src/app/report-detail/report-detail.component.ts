import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { ChatbotComponent } from '../chatbot/chatbot.component';

@Component({
  selector: 'app-report-detail',
  standalone: true,
  imports: [CommonModule, ChatbotComponent],
  templateUrl: './report-detail.component.html',
  styleUrls: ['./report-detail.component.scss']
})
export class ReportDetailComponent implements OnInit {
  report: any = null;

  constructor(private router: Router) {
    const state = this.router.getCurrentNavigation()?.extras.state;
    if (state && state['report']) {
      this.report = state['report'];
    } else {
      // For cases where people refresh or don't have state, wait for OnInit to redirect back
    }
  }

  ngOnInit() {
    if (!this.report) {
      // Read from history state alternative
      this.report = history.state.report;
      if (!this.report) {
        this.router.navigate(['/reports']);
      }
    }
  }

  getRiskLevelColor(probability: number): string {
    if (probability < 0.3) return '#16a34a';
    if (probability < 0.6) return '#d97706';
    return '#dc2626';
  }

  getRiskLevelText(probability: number): string {
    if (probability < 0.3) return 'Low Risk';
    if (probability < 0.6) return 'Medium Risk';
    return 'High Risk';
  }

  formatExplanation(text: string): string {
    if (!text) return '';
    let formatted = text.replace(/\*\*(.*?)\*\*/g, '<strong style="color: #0f766e; font-weight: 600; display: block; margin-top: 10px; margin-bottom: 4px;">$1</strong>');
    formatted = formatted.replace(/\n/g, '<br>');
    return formatted;
  }

  goBack() {
    this.router.navigate(['/reports']);
  }
}
