import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL } from '../../core/api';
import { AgentChatRequest, AgentChatResponse } from './support-chat.models';

@Injectable({ providedIn: 'root' })
export class SupportChatService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = API_BASE_URL;

  sendMessage(request: AgentChatRequest): Observable<AgentChatResponse> {
    return this.http.post<AgentChatResponse>(`${this.apiUrl}/agent/chat`, request);
  }
}
