import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router } from '@angular/router';
import { convertToParamMap } from '@angular/router';
import { of } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { HotelDetailService } from '../hotels/services/hotel-detail.service';
import { StaffChat } from './staff-chat';
import { StaffChatService } from './staff-chat.service';

describe('StaffChat', () => {
  const conversation = {
    id: 21,
    hotel_id: 17,
    hotel_name: 'Policy Hotel',
    customer_id: 4,
    status: 'open' as const,
    created_at: '2026-12-24T10:00:00Z',
    updated_at: '2026-12-24T10:00:00Z',
    last_message: 'I need help.',
  };
  const message = {
    id: 30,
    conversation_id: 21,
    sender_id: 4,
    sender_type: 'customer' as const,
    content: 'I need help.',
    created_at: '2026-12-24T10:00:00Z',
  };

  let startConversation: ReturnType<typeof vi.fn>;
  let sendMessage: ReturnType<typeof vi.fn>;
  let getMessages: ReturnType<typeof vi.fn>;
  let navigate: ReturnType<typeof vi.fn>;

  beforeEach(async () => {
    startConversation = vi.fn().mockReturnValue(of(conversation));
    sendMessage = vi.fn().mockReturnValue(of({ ...message, id: 31, content: 'Thanks.' }));
    getMessages = vi.fn().mockReturnValue(of([message]));
    navigate = vi.fn().mockResolvedValue(true);

    await TestBed.configureTestingModule({
      imports: [StaffChat],
      providers: [
        {
          provide: ActivatedRoute,
          useValue: {
            paramMap: of(convertToParamMap({})),
            queryParamMap: of(convertToParamMap({ hotel_id: '17' })),
          },
        },
        { provide: Router, useValue: { navigate } },
        { provide: AuthService, useValue: { role: () => 'customer' } },
        {
          provide: HotelDetailService,
          useValue: {
            getHotel: () => of({ id: 17, owner_id: 9, name: 'Policy Hotel', location: 'Goa' }),
          },
        },
        {
          provide: StaffChatService,
          useValue: {
            getConversations: () => of([]),
            startConversation,
            sendMessage,
            getMessages,
            closeConversation: () => of({ ...conversation, status: 'closed' }),
          },
        },
      ],
    }).compileComponents();
  });

  it('starts a new hotel staff conversation with the first customer message', () => {
    const fixture = TestBed.createComponent(StaffChat);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.firstMessage = '  I need help with check-in.  ';
    component.startConversation();

    expect(startConversation).toHaveBeenCalledWith(17, 'I need help with check-in.');
    expect(navigate).toHaveBeenCalledWith(['/staff-chat', 21]);
    expect(component.conversations()).toEqual([conversation]);
  });

  it('sends a reply in the selected open conversation and appends it to the thread', () => {
    const fixture = TestBed.createComponent(StaffChat);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.openConversation(21);
    component.activeConversation.set(conversation);
    component.messages.set([message]);
    component.draft = '  Thanks.  ';
    component.sendMessage();

    expect(getMessages).toHaveBeenCalledWith(21);
    expect(sendMessage).toHaveBeenCalledWith(21, 'Thanks.');
    expect(component.messages().map((item) => item.content)).toEqual(['I need help.', 'Thanks.']);
    expect(component.draft).toBe('');
  });
});
