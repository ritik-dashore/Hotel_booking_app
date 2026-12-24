import { Component, OnInit, inject, signal } from '@angular/core';
import { HttpErrorResponse } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { Hotel } from '../hotels/models/hotel.models';
import { HotelDetailService } from '../hotels/services/hotel-detail.service';
import { ChatMessage } from './support-chat.models';
import { SupportChatService } from './support-chat.service';

@Component({
  selector: 'app-support-chat',
  imports: [FormsModule, RouterLink],
  templateUrl: './support-chat.html',
  styleUrl: './support-chat.css',
})
export class SupportChat implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly hotelService = inject(HotelDetailService);
  private readonly chatService = inject(SupportChatService);

  readonly hotel = signal<Hotel | null>(null);
  readonly loadingHotel = signal(true);
  readonly sending = signal(false);
  readonly errorMessage = signal('');
  readonly conversationId = signal<string | null>(null);
  readonly messages = signal<ChatMessage[]>([
    {
      role: 'assistant',
      content: 'Hi! I can help with this hotel’s details, policies, room options, availability, and bookings.',
    },
  ]);
  draft = '';

  private hotelId: number | null = null;

  ngOnInit(): void {
    const hotelId = Number(this.route.snapshot.paramMap.get('id'));
    if (!Number.isInteger(hotelId) || hotelId <= 0) {
      this.errorMessage.set('This hotel could not be found.');
      this.loadingHotel.set(false);
      return;
    }

    this.hotelId = hotelId;
    this.hotelService.getHotel(hotelId).subscribe({
      next: (hotel) => {
        this.hotel.set(hotel);
        this.loadingHotel.set(false);
      },
      error: () => {
        this.errorMessage.set('Hotel details could not be loaded. Please try again later.');
        this.loadingHotel.set(false);
      },
    });
  }

  sendMessage(): void {
    const question = this.draft.trim();
    const hotel = this.hotel();
    if (!question || this.hotelId === null || !hotel || this.sending()) {
      return;
    }

    this.messages.update((messages) => [...messages, { role: 'customer', content: question }]);
    this.draft = '';
    this.errorMessage.set('');
    this.sending.set(true);

    const conversationId = this.conversationId();
    const message = conversationId
      ? question
      : [
          `The customer is viewing ${hotel.name} (hotel ID ${hotel.id}).`,
          'For questions about this hotel or a request to contact its staff, use this hotel ID.',
          'If the customer clearly asks about a different hotel, use that hotel instead.',
          `Customer message: ${question}`,
        ].join('\n');

    this.chatService.sendMessage({
      message,
      ...(conversationId ? { conversation_id: conversationId } : {}),
    }).subscribe({
      next: (response) => {
        this.conversationId.set(response.conversation_id);
        this.messages.update((messages) => [
          ...messages,
          { role: 'assistant', content: response.reply },
        ]);
        this.sending.set(false);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.getErrorMessage(error));
        this.messages.update((messages) => {
          const lastMessage = messages.at(-1);
          return lastMessage?.role === 'customer' && lastMessage.content === question
            ? messages.slice(0, -1)
            : messages;
        });
        this.draft = question;
        this.sending.set(false);
      },
    });
  }

  private getErrorMessage(error: unknown): string {
    if (error instanceof HttpErrorResponse && error.status === 401) {
      return 'Your login session is invalid or expired. Please sign in again and retry.';
    }

    if (error instanceof HttpErrorResponse && error.status === 503) {
      const detail = error.error?.detail;
      return typeof detail === 'string'
        ? detail
        : 'The AI assistant is temporarily unavailable. Please try again.';
    }

    return 'I could not get a response right now. Please try again.';
  }
}
