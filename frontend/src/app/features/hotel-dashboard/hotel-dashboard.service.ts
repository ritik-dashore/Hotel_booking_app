import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Booking } from '../bookings/models/booking.models';
import { Hotel } from '../hotels/models/hotel.models';
import { Room } from '../hotels/models/room.models';

@Injectable({ providedIn: 'root' })
export class HotelDashboardService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = 'http://127.0.0.1:8002/api';

  getMyHotels(): Observable<Hotel[]> {
    return this.http.get<Hotel[]>(`${this.apiUrl}/hotels/mine`);
  }

  createHotel(request: { name: string; location: string; description?: string | null }): Observable<Hotel> {
    return this.http.post<Hotel>(`${this.apiUrl}/hotels`, request);
  }

  updateHotel(hotelId: number, request: { name?: string; location?: string; description?: string | null }): Observable<Hotel> {
    return this.http.put<Hotel>(`${this.apiUrl}/hotels/${hotelId}`, request);
  }

  deleteHotel(hotelId: number): Observable<void> {
    return this.http.delete<void>(`${this.apiUrl}/hotels/${hotelId}`);
  }

  getRooms(hotelId: number): Observable<Room[]> {
    return this.http.get<Room[]>(`${this.apiUrl}/hotels/${hotelId}/rooms`);
  }

  createRoom(hotelId: number, request: { name: string; category: string; capacity: number; quantity: number; price_per_night: number }): Observable<Room> {
    return this.http.post<Room>(`${this.apiUrl}/hotels/${hotelId}/rooms`, request);
  }

  deleteRoom(hotelId: number, roomId: number): Observable<void> {
    return this.http.delete<void>(`${this.apiUrl}/hotels/${hotelId}/rooms/${roomId}`);
  }

  getBookings(hotelId: number): Observable<Booking[]> {
    return this.http.get<Booking[]>(`${this.apiUrl}/hotels/${hotelId}/bookings`);
  }
}
