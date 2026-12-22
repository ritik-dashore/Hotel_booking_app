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

  it('sends the customer question to the hotel RAG API and renders the answer with sources', () => {
    const fixture = TestBed.createComponent(SupportChat);
    fixture.detectChanges();

    const component = fixture.componentInstance;
    component.draft = 'What is the cancellation policy?';
    component.sendMessage();

    const request = httpTesting.expectOne('/api/hotels/17/documents/answer');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ query: 'What is the cancellation policy?' });
    request.flush({
      answer: 'Refunds are available up to 48 hours before check-in.',
      sources: [
        {
          document_id: 22,
          chunk_index: 1,
          text: 'Cancellations are refundable up to 48 hours before check-in.',
          score: 0.94,
        },
      ],
    });

    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;
    expect(component.messages().at(-1)?.content).toContain('Refunds are available');
    expect(compiled.querySelector('.sources')?.textContent).toContain('48 hours before check-in');
    expect(component.draft).toBe('');
  });

  it('does not send an empty question', () => {
    const fixture = TestBed.createComponent(SupportChat);
    fixture.detectChanges();

    fixture.componentInstance.draft = '  ';
    fixture.componentInstance.sendMessage();

    httpTesting.expectNone('/api/hotels/17/documents/answer');
  });
});
