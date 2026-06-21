import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders } from '@angular/common/http';
import { Observable, of } from 'rxjs';
import { map, tap } from 'rxjs/operators';

@Injectable({
  providedIn: 'root'
})
export class AuthService {
  private baseUrl = '';
  private sessionIdKey = 'sessionId';
  private userKey = 'user';

  constructor(private http: HttpClient) {}

  login(email: string, password: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/api/auth/login`, { email, password })
      .pipe(
        tap(response => {
          if (response.session_id) {
            localStorage.setItem(this.sessionIdKey, response.session_id);
            localStorage.setItem(this.userKey, JSON.stringify(response.user));
          }
        })
      );
  }

  register(userData: any): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/api/auth/register`, userData)
      .pipe(
        tap(response => {
          if (response.session_id) {
            localStorage.setItem(this.sessionIdKey, response.session_id);
            localStorage.setItem(this.userKey, JSON.stringify(response.user));
          }
        })
      );
  }

  logout(): Observable<any> {
    const sessionId = this.getSessionId();
    const body = sessionId ? { session_id: sessionId } : {};
    
    return this.http.post(`${this.baseUrl}/api/auth/logout`, body)
      .pipe(
        tap(() => {
          this.clearSession();
        })
      );
  }

  isLoggedIn(): boolean {
    return !!this.getSessionId() && !!this.getUser();
  }

  getSessionId(): string | null {
    return localStorage.getItem(this.sessionIdKey);
  }

  getUser(): any {
    const user = localStorage.getItem(this.userKey);
    return user ? JSON.parse(user) : null;
  }

  clearSession(): void {
    localStorage.removeItem(this.sessionIdKey);
    localStorage.removeItem(this.userKey);
  }

  // Method to add session_id to requests
  addSessionToParams(params: any = {}): any {
    const sessionId = this.getSessionId();
    if (sessionId) {
      params.session_id = sessionId;
    }
    return params;
  }
}
