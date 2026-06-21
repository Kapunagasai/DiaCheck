import { Component, Input, Output, EventEmitter, ElementRef, ViewChild, AfterViewChecked, ChangeDetectorRef } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { ReportService } from '../services/report.service';

@Component({
  selector: 'app-chatbot',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './chatbot.component.html',
  styleUrls: ['./chatbot.component.scss']
})
export class ChatbotComponent implements AfterViewChecked {
  @Input() isFloating: boolean = false;
  @Input() reportId?: number;
  @Output() closeChat = new EventEmitter<void>();
  @Output() toggleMaximize = new EventEmitter<boolean>();

  isMaximized: boolean = false;
  messages: any[] = [];
  newMessage = '';
  isLoading = false;
  isTyping = false;
  private shouldScroll = false;

  @ViewChild('chatMessages') private chatMessagesContainer!: ElementRef;

  constructor(private router: Router, private reportService: ReportService, private sanitizer: DomSanitizer, private cdr: ChangeDetectorRef) {
    this.initializeChat();
  }

  ngAfterViewChecked() {
    if (this.shouldScroll) {
      this.scrollToBottom();
      this.shouldScroll = false;
    }
  }

  scrollToBottom(): void {
    try {
      const el = this.chatMessagesContainer.nativeElement;
      el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
    } catch (err) { }
  }

  initializeChat() {
    this.messages = [
      {
        id: 1,
        type: 'bot',
        text: 'Hello! I\'m your Women\'s Health AI assistant. How can I help you with your diabetes risk assessment or prevention today?',
        timestamp: new Date()
      }
    ];
  }

  sendMessage() {
    if (!this.newMessage.trim()) return;

    const userMessage = {
      id: this.messages.length + 1,
      type: 'user',
      text: this.newMessage,
      timestamp: new Date()
    };

    this.messages.push(userMessage);
    this.newMessage = '';
    this.isTyping = true;
    this.shouldScroll = true;  // scroll after user message renders

    // Live API call to backend
    this.generateBotResponse();
  }

  generateBotResponse() {
    // Build chat history: only include actual user/bot exchanges
    // Skip the initial greeting message (first bot message with no prior user message)
    // Groq requires: first message must be 'user', and roles alternate user/assistant
    const userAndBotMessages = this.messages.filter(m => m.type === 'user' || m.type === 'bot');

    // Find where the first user message is, and only send from there
    const firstUserIdx = userAndBotMessages.findIndex(m => m.type === 'user');
    const conversationMessages = firstUserIdx >= 0 ? userAndBotMessages.slice(firstUserIdx) : [];

    const chatHistory = conversationMessages.map(m => ({
      role: m.type === 'user' ? 'user' : 'assistant',
      content: m.text || ''
    })).filter(m => m.role === 'user' || m.role === 'assistant');

    this.reportService.getChatbotResponse(chatHistory, this.reportId).subscribe({
      next: (res) => {
        const botMessage = {
          id: this.messages.length + 1,
          type: 'bot',
          text: res.response,
          timestamp: new Date()
        };
        this.messages.push(botMessage);
        this.isTyping = false;
      },
      error: (err) => {
        console.error('Chatbot API Error Details:', err);
        console.error('Full Error Object:', JSON.stringify(err));
        let errorText = 'I apologize, but I encountered an error connecting to my clinical reasoning engine. Please try again in a moment.';

        if (err.status === 0) {
          errorText = `Connection Error: The API proxy could not reach the backend. Please restart the Angular dev server (ng serve) and ensure the Python backend is running on port 8002.`;
        } else if (err.error && err.error.detail) {
          errorText = `Server Error (${err.status}): ${err.error.detail}`;
        } else if (err.status) {
          errorText = `Request Error (${err.status}): ${JSON.stringify(err.error || 'Check browser console for CORS/Network logs')}`;
        }

        const errorMessage = {
          id: this.messages.length + 1,
          type: 'bot',
          text: errorText,
          timestamp: new Date()
        };
        this.messages.push(errorMessage);
        this.isTyping = false;
      }
    });
  }

  handleKeyPress(event: KeyboardEvent) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      this.sendMessage();
    }
  }

  navigateToReports() {
    this.router.navigate(['/reports']);
  }

  navigateToDashboard() {
    this.router.navigate(['/dashboard']);
  }

  clearChat() {
    this.initializeChat();
  }

  formatTime(date: Date): string {
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }

  parseMarkdown(text: string): SafeHtml {
    if (!text) return this.sanitizer.bypassSecurityTrustHtml('');

    let html = text
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');

    const hasUrgentWarning = /⚠️\s*\*\*URGENT/i.test(html);

    html = html
      // 1. Horizontal Dividers (Aesthetic Boxes)
      .replace(/(═══|---+\s*)/g, '<hr class="aesthetic-divider">')

      // 2. Section Headers with Emojis (e.g., ### 🩺 **HEALTH** or ### 🩺 HEALTH)
      .replace(/^(###\s*)?(\u2695|\u2694|\u2696|\u2697|🩺|📊|🧘|🥗|🏁)\s+\*?\*?(.+?)\*?\*?$/gm,
        '<h4 class="aesthetic-section-header"><span class="header-icon">$2</span> $3</h4>')

      // 3. Normal Bold: **text**
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')

      // 4. Numbered list items (Handles 1. Item or 1 Item)
      .replace(/^\s*(\d+)[.\s]\s*[\•\-\*]*\s*(.+)$/gm, '<li class="num-item"><span class="num">$1</span> $2</li>')

      // 5. Bullet list items
      .replace(/^\s*[\-\•\*\u2022]\s*(.+)$/gm, '<li class="bullet-item">$1</li>')

      // 6. Tables (Strict Clinical Schema)
      .replace(/^\|(.+)\|$/gm, (m, content) => {
        const cells = content.split('|').map((c: string) => `<td>${c.trim()}</td>`).join('');
        return `<tr class="table-row">${cells}</tr>`;
      })
      .replace(/(<tr class="table-row">.+?<\/tr>\n?)+/g, (m) => `<div class="table-container"><table class="aesthetic-table">${m}</table></div>`)

      // 7. Paragraph and Line Breaks
      .replace(/\n\n/g, '</p><p class="message-para">')
      .replace(/\n/g, '<br>');

    // Post-processing: Correcting table headers (turning first tr into thead)
    html = html.replace(/<table class="aesthetic-table"><tr class="table-row"><td>Indicator<\/td><td>Data Point<\/td><td>Status<\/td><td>Insight<\/td><\/tr>/g,
      '<table class="aesthetic-table"><thead><tr><th>Indicator</th><th>Data Point</th><th>Status</th><th>Insight</th></tr></thead>');

    if (hasUrgentWarning) {
      html = `<div class="urgent-warning-banner">
        <div class="warning-icon">⚠️</div>
        <div class="warning-content">
          <strong>URGENT MEDICAL ATTENTION NEEDED</strong>
          <p>Your results indicate high diabetes risk. Please consult your doctor immediately.</p>
        </div>
      </div>` + html;
    }

    if (!html.startsWith('<h') && !html.startsWith('<ol') && !html.startsWith('<ul') && !html.startsWith('<p') && !html.startsWith('<div')) {
      html = `<p class="message-para">${html}</p>`;
    }

    return this.sanitizer.bypassSecurityTrustHtml(html);
  }

  close() {
    this.closeChat.emit();
  }

  toggleFull() {
    this.isMaximized = !this.isMaximized;
    this.toggleMaximize.emit(this.isMaximized);
  }
}
