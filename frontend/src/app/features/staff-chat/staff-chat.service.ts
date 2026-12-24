import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { API_BASE_URL } from '../../core/api';
import { StaffChatConversation, StaffChatMessage } from './staff-chat.models';

@Injectable({ providedIn: 'root' })
export class StaffChatService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = `${API_BASE_URL}/staff-chat`;

  getConversations(): Observable<StaffChatConversation[]> {
    return this.http.get<StaffChatConversation[]>(`${this.apiUrl}/conversations`);
  }

  startConversation(hotelId: number, content: string): Observable<StaffChatConversation> {
    return this.http.post<StaffChatConversation>(`${this.apiUrl}/conversations`, {
      hotel_id: hotelId,
      content,
    });
  }

  getMessages(conversationId: number): Observable<StaffChatMessage[]> {
    return this.http.get<StaffChatMessage[]>(
      `${this.apiUrl}/conversations/${conversationId}/messages`,
    );
  }

  sendMessage(conversationId: number, content: string): Observable<StaffChatMessage> {
    return this.http.post<StaffChatMessage>(
      `${this.apiUrl}/conversations/${conversationId}/messages`,
      { content },
    );
  }

  closeConversation(conversationId: number): Observable<StaffChatConversation> {
    return this.http.post<StaffChatConversation>(
      `${this.apiUrl}/conversations/${conversationId}/close`,
      {},
    );
  }
}
