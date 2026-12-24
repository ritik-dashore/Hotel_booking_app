import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { Subscription, timer } from 'rxjs';
import { switchMap } from 'rxjs/operators';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';

import { AuthService } from '../../core/auth/auth.service';
import { Hotel } from '../hotels/models/hotel.models';
import { HotelDetailService } from '../hotels/services/hotel-detail.service';
import { StaffChatConversation, StaffChatMessage } from './staff-chat.models';
import { StaffChatService } from './staff-chat.service';

@Component({
  selector: 'app-staff-chat',
  imports: [DatePipe, FormsModule, RouterLink],
  templateUrl: './staff-chat.html',
  styleUrl: './staff-chat.css',
})
export class StaffChat implements OnInit, OnDestroy {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  private readonly auth = inject(AuthService);
  private readonly staffChat = inject(StaffChatService);
  private readonly hotelService = inject(HotelDetailService);
  private polling?: Subscription;

  readonly conversations = signal<StaffChatConversation[]>([]);
  readonly activeConversation = signal<StaffChatConversation | null>(null);
  readonly messages = signal<StaffChatMessage[]>([]);
  readonly targetHotel = signal<Hotel | null>(null);
  readonly loading = signal(true);
  readonly loadingMessages = signal(false);
  readonly sending = signal(false);
  readonly closing = signal(false);
  readonly errorMessage = signal('');
  readonly isCustomer = this.auth.role() === 'customer';

  draft = '';
  firstMessage = '';
  private targetHotelId: number | null = null;
  private activeConversationId: number | null = null;

  ngOnInit(): void {
    this.loadConversations();
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const rawHotelId = params.get('hotel_id');
      const hotelId = rawHotelId === null ? null : Number(rawHotelId);
      this.targetHotelId = Number.isInteger(hotelId) && hotelId !== null && hotelId > 0
        ? hotelId
        : null;
      this.targetHotel.set(null);
      if (this.targetHotelId !== null && this.isCustomer) {
        this.hotelService.getHotel(this.targetHotelId).subscribe({
          next: (hotel) => this.targetHotel.set(hotel),
          error: () => this.errorMessage.set('Hotel details could not be loaded. Please try again.'),
        });
      }
    });
    this.route.paramMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const rawId = params.get('conversationId');
      const conversationId = rawId === null ? null : Number(rawId);
      if (!Number.isInteger(conversationId) || conversationId === null || conversationId <= 0) {
        this.stopPolling();
        this.activeConversationId = null;
        this.activeConversation.set(null);
        this.messages.set([]);
        this.loading.set(false);
        return;
      }
      this.openConversation(conversationId);
    });
  }

  ngOnDestroy(): void {
    this.stopPolling();
  }

  loadConversations(): void {
    this.errorMessage.set('');
    this.staffChat.getConversations().subscribe({
      next: (conversations) => {
        this.conversations.set(conversations);
        this.loading.set(false);
        if (this.activeConversationId !== null) {
          this.activeConversation.set(
            conversations.find((conversation) => conversation.id === this.activeConversationId) ?? null,
          );
        }
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error, 'Staff conversations could not be loaded.'));
        this.loading.set(false);
      },
    });
  }

  startConversation(): void {
    const hotelId = this.targetHotelId;
    const content = this.firstMessage.trim();
    if (hotelId === null || !content || this.sending()) {
      return;
    }

    this.sending.set(true);
    this.errorMessage.set('');
    this.staffChat.startConversation(hotelId, content).subscribe({
      next: (conversation) => {
        this.firstMessage = '';
        this.sending.set(false);
        this.conversations.update((current) => [
          conversation,
          ...current.filter((item) => item.id !== conversation.id),
        ]);
        void this.router.navigate(['/staff-chat', conversation.id]);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error, 'The staff conversation could not be started.'));
        this.sending.set(false);
      },
    });
  }

  openConversation(conversationId: number): void {
    this.activeConversationId = conversationId;
    this.stopPolling();
    this.activeConversation.set(
      this.conversations().find((conversation) => conversation.id === conversationId) ?? null,
    );
    this.loadingMessages.set(true);
    this.loadMessages(conversationId, true);
  }

  selectConversation(conversationId: number): void {
    void this.router.navigate(['/staff-chat', conversationId]);
  }

  sendMessage(): void {
    const conversation = this.activeConversation();
    const content = this.draft.trim();
    if (!conversation || conversation.status !== 'open' || !content || this.sending()) {
      return;
    }

    this.sending.set(true);
    this.errorMessage.set('');
    this.staffChat.sendMessage(conversation.id, content).subscribe({
      next: (message) => {
        this.messages.update((messages) => [...messages, message]);
        this.draft = '';
        this.sending.set(false);
        this.loadConversations();
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error, 'Your message could not be sent.'));
        this.sending.set(false);
      },
    });
  }

  closeConversation(): void {
    const conversation = this.activeConversation();
    if (!conversation || conversation.status !== 'open' || this.closing()) {
      return;
    }

    this.closing.set(true);
    this.stopPolling();
    this.staffChat.closeConversation(conversation.id).subscribe({
      next: (closedConversation) => {
        this.activeConversation.set(closedConversation);
        this.conversations.update((items) =>
          items.map((item) => item.id === closedConversation.id ? closedConversation : item),
        );
        this.closing.set(false);
        this.loadMessages(conversation.id);
      },
      error: (error: unknown) => {
        this.errorMessage.set(this.describeError(error, 'The conversation could not be closed.'));
        this.closing.set(false);
      },
    });
  }

  refresh(): void {
    this.loadConversations();
    if (this.activeConversationId !== null) {
      this.loadMessages(this.activeConversationId);
    }
  }

  private loadMessages(conversationId: number, startPolling = false): void {
    this.staffChat.getMessages(conversationId).subscribe({
      next: (messages) => {
        if (this.activeConversationId !== conversationId) {
          return;
        }
        this.messages.set(messages);
        this.loadingMessages.set(false);
        if (startPolling) {
          this.startPolling(conversationId);
        }
      },
      error: (error: unknown) => {
        this.loadingMessages.set(false);
        this.errorMessage.set(this.describeError(error, 'Messages could not be loaded.'));
      },
    });
  }

  private startPolling(conversationId: number): void {
    this.stopPolling();
    this.polling = timer(5000, 5000)
      .pipe(switchMap(() => this.staffChat.getMessages(conversationId)))
      .subscribe({
        next: (messages) => {
          if (this.activeConversationId === conversationId) {
            this.messages.set(messages);
          }
        },
        error: (error: unknown) => {
          this.errorMessage.set(this.describeError(error, 'New messages could not be checked.'));
        },
      });
  }

  private stopPolling(): void {
    this.polling?.unsubscribe();
    this.polling = undefined;
  }

  private describeError(error: unknown, fallback: string): string {
    if (error instanceof HttpErrorResponse && error.status === 401) {
      return 'Please sign in again to use staff chat.';
    }
    if (error instanceof HttpErrorResponse && error.status === 403) {
      return 'You do not have access to this staff conversation.';
    }
    if (error instanceof HttpErrorResponse && error.status === 409) {
      return 'This conversation is closed and cannot receive new messages.';
    }
    return fallback;
  }
}
