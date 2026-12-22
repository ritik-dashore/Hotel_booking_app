import { Component, OnInit, inject, signal } from '@angular/core';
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
  readonly messages = signal<ChatMessage[]>([
    {
      role: 'assistant',
      content: 'Hi! Ask me about this hotel’s cancellation, refund, check-in, or other policies.',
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
    const hotelId = this.hotelId;
    if (!question || hotelId === null || this.sending()) {
      return;
    }

    this.messages.update((messages) => [...messages, { role: 'customer', content: question }]);
    this.draft = '';
    this.errorMessage.set('');
    this.sending.set(true);

    this.chatService.askHotelPolicyQuestion(hotelId, { query: question }).subscribe({
      next: (response) => {
        this.messages.update((messages) => [
          ...messages,
          { role: 'assistant', content: response.answer, sources: response.sources },
        ]);
        this.sending.set(false);
      },
      error: () => {
        this.errorMessage.set('I could not get an answer right now. Please try again.');
        this.sending.set(false);
      },
    });
  }
}
