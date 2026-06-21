import { Injectable } from '@angular/core';
import { BehaviorSubject } from 'rxjs';

@Injectable({
  providedIn: 'root'
})
export class ChatbotService {
  private isOpenSubject = new BehaviorSubject<boolean>(false);
  private isMaximizedSubject = new BehaviorSubject<boolean>(false);

  isOpen$ = this.isOpenSubject.asObservable();
  isMaximized$ = this.isMaximizedSubject.asObservable();

  toggleChatbot() {
    this.isOpenSubject.next(!this.isOpenSubject.value);
    if (!this.isOpenSubject.value) {
      this.isMaximizedSubject.next(false);
    }
  }

  setMaximized(value: boolean) {
    this.isMaximizedSubject.next(value);
  }

  openChatbot() {
    this.isOpenSubject.next(true);
  }

  closeChatbot() {
    this.isOpenSubject.next(false);
    this.isMaximizedSubject.next(false);
  }
}
