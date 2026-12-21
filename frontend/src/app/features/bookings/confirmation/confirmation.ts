import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { Booking } from '../models/booking.models';
import { BookingService } from '../services/booking.service';

@Component({
  selector: 'app-booking-confirmation',
  imports: [RouterLink],
  templateUrl: './confirmation.html',
  styleUrl: './confirmation.css',
})
export class BookingConfirmation implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly bookingService = inject(BookingService);

  readonly booking = signal<Booking | null>(null);
  readonly loading = signal(true);
  readonly errorMessage = signal('');

  ngOnInit(): void {
    const bookingId = Number(this.route.snapshot.paramMap.get('id'));
    this.bookingService.getDetails(bookingId).subscribe({
      next: (booking) => {
        this.booking.set(booking);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Booking details could not be loaded.');
        this.loading.set(false);
      },
    });
  }
}
