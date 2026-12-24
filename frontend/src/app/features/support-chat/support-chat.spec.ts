import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideHttpClient } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute } from '@angular/router';
import { of } from 'rxjs';

import { HotelDetailService } from '../hotels/services/hotel-detail.service';
import { SupportChat } from './support-chat';

describe('SupportChat', () => {
  let httpTesting: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SupportChat],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: { get: () => '17' } } },
        },
        {
          provide: HotelDetailService,
          useValue: {
            getHotel: () => of({ id: 17, owner_id: 3, name: 'Policy Hotel', location: 'Goa', description: null }),
          },
        },
      ],
    }).compileComponents();
    httpTesting = TestBed.inject(HttpTestingController);
  });

  afterEach(() => httpTesting.verify());

  it('starts an agent conversation and continues it using the returned conversation ID', () => {
    const fixture = TestBed.createComponent(SupportChat);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.draft = 'What is the cancellation policy?';
    component.sendMessage();

    const request = httpTesting.expectOne('/api/agent/chat');
    expect(request.request.method).toBe('POST');
    expect(request.request.body.message).toContain('Policy Hotel (hotel ID 17)');
    expect(request.request.body.message).toContain('Customer message: What is the cancellation policy?');
    expect(request.request.body.conversation_id).toBeUndefined();
    request.flush({
      conversation_id: 'agent-conversation-uuid',
      reply: 'This hotel allows cancellation up to 48 hours before check-in.',
    });

    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    expect(component.messages().at(-1)?.content).toContain('48 hours before check-in');
    expect(compiled.querySelectorAll('.message-content').item(2)?.textContent).toContain('48 hours');
    expect(component.conversationId()).toBe('agent-conversation-uuid');
    expect(component.draft).toBe('');

    component.draft = 'What about check-in time?';
    component.sendMessage();

    const followUpRequest = httpTesting.expectOne('/api/agent/chat');
    expect(followUpRequest.request.body.conversation_id).toBe('agent-conversation-uuid');
    expect(followUpRequest.request.body.message).toContain('Customer message: What about check-in time?');
    followUpRequest.flush({
      conversation_id: 'agent-conversation-uuid',
      reply: 'Check-in time is listed in the hotel policy.',
    });

    expect(component.messages().at(-1)?.content).toContain('Check-in time');
  });

  it('does not send an empty question', () => {
    const fixture = TestBed.createComponent(SupportChat);
    fixture.detectChanges();

    fixture.componentInstance.draft = '  ';
    fixture.componentInstance.sendMessage();

    httpTesting.expectNone('/api/agent/chat');
  });

  it('shows a safe backend error and allows the customer to retry', () => {
    const fixture = TestBed.createComponent(SupportChat);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.draft = 'Can I book a room?';
    component.sendMessage();
    httpTesting.expectOne('/api/agent/chat').flush(
      { detail: 'The AI assistant could not complete the request. Please try again.' },
      { status: 503, statusText: 'Service Unavailable' },
    );

    expect(component.errorMessage()).toContain('Please try again');
    expect(component.sending()).toBe(false);
    expect(component.draft).toBe('Can I book a room?');

    component.sendMessage();
    const retryRequest = httpTesting.expectOne('/api/agent/chat');
    expect(retryRequest.request.body.conversation_id).toBeUndefined();
    retryRequest.flush({
      conversation_id: 'retry-conversation',
      reply: 'I can help you with that.',
    });

    expect(component.errorMessage()).toBe('');
    expect(component.conversationId()).toBe('retry-conversation');
  });
});
