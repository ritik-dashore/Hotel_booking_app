import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL } from '../../../core/api';
import { Booking, BookingCreate, RefundStatusResponse } from '../models/booking.models';

@Injectable({ providedIn: 'root' })
export class BookingService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = `${API_BASE_URL}/bookings`;

  create(request: BookingCreate): Observable<Booking> {
    return this.http.post<Booking>(this.apiUrl, request);
  }

  getHistory(): Observable<Booking[]> {
    return this.http.get<Booking[]>(this.apiUrl);
  }

  getDetails(bookingId: number): Observable<Booking> {
    return this.http.get<Booking>(`${this.apiUrl}/${bookingId}`);
  }

  cancel(bookingId: number, cancellationDate?: string): Observable<Booking> {
    return this.http.post<Booking>(`${this.apiUrl}/${bookingId}/cancel`, {
      cancellation_date: cancellationDate ?? null,
    });
  }

  getRefund(bookingId: number): Observable<RefundStatusResponse> {
    return this.http.get<RefundStatusResponse>(`${this.apiUrl}/${bookingId}/refund`);
  }
}
