import { Component } from '@angular/core';
import { RouterOutlet } from '@angular/router';
import { CommonModule } from '@angular/common';
import { NavbarComponent } from './navbar/navbar.component';

import { ChatbotComponent } from './chatbot/chatbot.component';
import { ChatbotService } from './services/chatbot.service';
import { AuthService } from './services/auth.service';
import { Subscription } from 'rxjs';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet, CommonModule, NavbarComponent, ChatbotComponent],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss']
})
export class AppComponent {
  isChatbotOpen = false;
  isChatbotMaximized = false;
  private subs = new Subscription();

  constructor(
    private chatbotService: ChatbotService,
    private authService: AuthService
  ) {}

  ngOnInit() {
    this.subs.add(this.chatbotService.isOpen$.subscribe(val => this.isChatbotOpen = val));
    this.subs.add(this.chatbotService.isMaximized$.subscribe(val => this.isChatbotMaximized = val));
  }

  ngOnDestroy() {
    this.subs.unsubscribe();
  }

  toggleChatbot() {
    this.chatbotService.toggleChatbot();
  }

  toggleChatbotMaximize(isMaximized: boolean) {
    this.chatbotService.setMaximized(isMaximized);
  }

  isLoggedIn(): boolean {
    return this.authService.isLoggedIn();
  }
}
