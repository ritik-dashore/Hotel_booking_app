import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL } from '../../core/api';
import { HotelPolicyAnswerRequest, HotelPolicyAnswerResponse } from './support-chat.models';

@Injectable({ providedIn: 'root' })
export class SupportChatService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = API_BASE_URL;

  askHotelPolicyQuestion(
    hotelId: number,
    request: HotelPolicyAnswerRequest,
  ): Observable<HotelPolicyAnswerResponse> {
    return this.http.post<HotelPolicyAnswerResponse>(
      `${this.apiUrl}/hotels/${hotelId}/documents/answer`,
      request,
    );
  }
}
