import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { Amenity, Hotel, HotelSearchFilters } from '../models/hotel.models';

@Injectable({ providedIn: 'root' })
export class HotelSearchService {
  private readonly http = inject(HttpClient);
//   private readonly apiUrl = 'http://127.0.0.1:8100/api';
  private readonly apiUrl = 'http://127.0.0.1:8002/api';

  search(filters: HotelSearchFilters): Observable<Hotel[]> {
    let params = new HttpParams();

    if (filters.location?.trim()) {
      params = params.set('location', filters.location.trim());
    }
    if (filters.min_price !== undefined) {
      params = params.set('min_price', String(filters.min_price));
    }
    if (filters.max_price !== undefined) {
      params = params.set('max_price', String(filters.max_price));
    }
    if (filters.min_capacity !== undefined) {
      params = params.set('min_capacity', String(filters.min_capacity));
    }
    filters.amenity_ids?.forEach((id) => {
      params = params.append('amenity_ids', String(id));
    });

    return this.http.get<Hotel[]>(`${this.apiUrl}/hotels`, { params });
  }

  getAmenities(): Observable<Amenity[]> {
    return this.http.get<Amenity[]>(`${this.apiUrl}/amenities`);
  }
}
