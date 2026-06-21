import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { ReportService } from '../services/report.service';
import { AuthService } from '../services/auth.service';
import { ChatbotService } from '../services/chatbot.service';

@Component({
  selector: 'app-reports',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './reports.component.html',
  styleUrls: ['./reports.component.scss']
})
export class ReportsComponent {
  testData = {
    pregnancies: '',
    glucose: '',
    bloodPressure: '',
    skinThickness: '',
    insulin: '',
    bmi: '',
    dpf: '',
    age: ''
  };
  reports: any[] = [];
  isLoading = false;
  showResults = false;
  currentResult: any = null;
  errorMessage = '';
  isEditMode = false;
  editingReport: any = null;
  editData: any = {};

  constructor(
    private router: Router,
    private reportService: ReportService,
    private authService: AuthService,
    private chatbotService: ChatbotService
  ) {
    this.loadReports();
  }

  loadReports() {
    this.reportService.getReports().subscribe({
      next: (data: any[]) => {
        this.reports = data.map((r: any) => ({
          ...r,
          date: r.created_at,
          isExpanded: false
        }));
      },
      error: () => { this.reports = []; }
    });
  }

  onSubmitTest() {
    this.isLoading = true;
    this.errorMessage = '';

    const payload = {
      pregnancies: parseFloat(this.testData.pregnancies) || 0,
      glucose: parseFloat(this.testData.glucose) || 0,
      blood_pressure: parseFloat(this.testData.bloodPressure) || 0,
      skin_thickness: parseFloat(this.testData.skinThickness) || 0,
      insulin: parseFloat(this.testData.insulin) || 0,
      bmi: parseFloat(this.testData.bmi) || 0,
      dpf: parseFloat(this.testData.dpf) || 0,
      age: parseFloat(this.testData.age) || 0
    };

    this.reportService.createReport(payload).subscribe({
      next: (result: any) => {
        this.currentResult = { ...result, date: result.created_at };
        this.reports.unshift(this.currentResult);
        this.showResults = true;
        this.isLoading = false;
        this.resetForm();
      },
      error: () => {
        this.errorMessage = 'Prediction failed. Please check your inputs and try again.';
        this.isLoading = false;
      }
    });
  }

  resetForm() {
    this.testData = {
      pregnancies: '',
      glucose: '',
      bloodPressure: '',
      skinThickness: '',
      insulin: '',
      bmi: '',
      dpf: '',
      age: ''
    };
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

  viewReportDetail(report: any) {
    this.router.navigate(['/report-detail'], { state: { report } });
  }

  navigateToDashboard() {
    this.router.navigate(['/dashboard']);
  }

  navigateToChatbot() {
    this.chatbotService.toggleChatbot();
  }

  editReport(report: any) {
    this.isEditMode = true;
    this.editingReport = report;
    this.editData = {
      pregnancies: report.pregnancies,
      glucose: report.glucose,
      bloodPressure: report.blood_pressure,
      skinThickness: report.skin_thickness,
      insulin: report.insulin,
      bmi: report.bmi,
      dpf: report.dpf,
      age: report.age
    };
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  cancelEdit() {
    this.isEditMode = false;
    this.editingReport = null;
    this.editData = {};
  }

  onSubmitEdit() {
    if (!this.editingReport) return;
    
    this.isLoading = true;
    this.errorMessage = '';

    const payload = {
      pregnancies: parseFloat(this.editData.pregnancies) || 0,
      glucose: parseFloat(this.editData.glucose) || 0,
      blood_pressure: parseFloat(this.editData.bloodPressure) || 0,
      skin_thickness: parseFloat(this.editData.skinThickness) || 0,
      insulin: parseFloat(this.editData.insulin) || 0,
      bmi: parseFloat(this.editData.bmi) || 0,
      dpf: parseFloat(this.editData.dpf) || 0,
      age: parseFloat(this.editData.age) || 0
    };

    this.reportService.updateReport(this.editingReport.id, payload).subscribe({
      next: (result: any) => {
        const index = this.reports.findIndex(r => r.id === this.editingReport.id);
        if (index !== -1) {
          this.reports[index] = { ...result, date: result.created_at };
        }
        this.isEditMode = false;
        this.editingReport = null;
        this.editData = {};
        this.isLoading = false;
        alert('Report updated successfully!');
      },
      error: () => {
        this.errorMessage = 'Update failed. Please check your inputs and try again.';
        this.isLoading = false;
      }
    });
  }

  deleteReport(report: any) {
    if (!confirm(`Are you sure you want to delete this report from ${new Date(report.date).toLocaleDateString()}?`)) {
      return;
    }

    this.reportService.deleteReport(report.id).subscribe({
      next: () => {
        this.reports = this.reports.filter(r => r.id !== report.id);
        if (this.currentResult?.id === report.id) {
          this.currentResult = null;
          this.showResults = false;
        }
        alert('Report deleted successfully!');
      },
      error: () => {
        alert('Failed to delete report. Please try again.');
      }
    });
  }
}
