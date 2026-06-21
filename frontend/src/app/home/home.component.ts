import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { AuthService } from '../services/auth.service';
import { ChatbotService } from '../services/chatbot.service';

@Component({
  selector: 'app-home',
  standalone: true,
  imports: [CommonModule],
  templateUrl: './home.component.html',
  styleUrls: ['./home.component.scss']
})
export class HomeComponent {
  constructor(
    private router: Router, 
    private authService: AuthService,
    private chatbotService: ChatbotService
  ) {}

  isLoggedIn(): boolean {
    return this.authService.isLoggedIn();
  }

  navigateToTest() {
    this.router.navigate(['/reports']);
  }

  navigateToLogin() {
    this.router.navigate(['/login']);
  }

  toggleChatbot() {
    this.chatbotService.toggleChatbot();
  }
}
