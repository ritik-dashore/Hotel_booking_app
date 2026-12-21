import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL } from '../../../core/api';
import { Amenity, Hotel } from '../models/hotel.models';
import { Room, RoomAvailability } from '../models/room.models';

@Injectable({ providedIn: 'root' })
export class HotelDetailService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = API_BASE_URL;

  getHotel(hotelId: number): Observable<Hotel> {
    return this.http.get<Hotel>(`${this.apiUrl}/hotels/${hotelId}`);
  }

  getRooms(hotelId: number): Observable<Room[]> {
    return this.http.get<Room[]>(`${this.apiUrl}/hotels/${hotelId}/rooms`);
  }

  getAmenities(hotelId: number): Observable<Amenity[]> {
    return this.http.get<Amenity[]>(`${this.apiUrl}/hotels/${hotelId}/amenities`);
  }

  checkAvailability(
    hotelId: number,
    roomId: number,
    checkIn: string,
    checkOut: string,
    roomsRequested = 1,
  ): Observable<RoomAvailability> {
    const params = new HttpParams()
      .set('check_in', checkIn)
      .set('check_out', checkOut)
      .set('rooms_requested', String(roomsRequested));

    return this.http.get<RoomAvailability>(
      `${this.apiUrl}/hotels/${hotelId}/rooms/${roomId}/availability`,
      { params },
    );
  }
}
