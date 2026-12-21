import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';

import { LoginRequest, RegisterRequest, TokenResponse, UserResponse } from './auth.models';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
//   private readonly apiUrl = 'http://127.0.0.1:8100/api/auth';
  private readonly apiUrl = 'http://127.0.0.1:8002/api/auth';
  private readonly tokenKey = 'hotel_booking_access_token';

  readonly isAuthenticated = signal(this.getToken() !== null);
  readonly role = signal<'customer' | 'hotel_owner' | null>(this.getRole());

  readonly isHotelOwner = () => this.role() === 'hotel_owner';

  register(request: RegisterRequest): Observable<UserResponse> {
    return this.http.post<UserResponse>(`${this.apiUrl}/register`, request);
  }

  login(request: LoginRequest): Observable<TokenResponse> {
    return this.http.post<TokenResponse>(`${this.apiUrl}/login`, request).pipe(
      tap((response) => {
        localStorage.setItem(this.tokenKey, response.access_token);
        this.isAuthenticated.set(true);
        this.role.set(this.decodeRole(response.access_token));
      }),
    );
  }

  logout(): void {
    localStorage.removeItem(this.tokenKey);
    this.isAuthenticated.set(false);
    this.role.set(null);
  }

  getToken(): string | null {
    return localStorage.getItem(this.tokenKey);
  }

  private getRole(): 'customer' | 'hotel_owner' | null {
    const token = this.getToken();
    return token ? this.decodeRole(token) : null;
  }

  private decodeRole(token: string): 'customer' | 'hotel_owner' | null {
    try {
      const payload = token.split('.')[1];
      const normalized = payload.replace(/-/g, '+').replace(/_/g, '/');
      const decoded = JSON.parse(atob(normalized));
      return decoded.role === 'hotel_owner' ? 'hotel_owner' : decoded.role === 'customer' ? 'customer' : null;
    } catch {
      return null;
    }
  }
}
