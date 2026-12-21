import { Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { Booking } from '../models/booking.models';
import { BookingService } from '../services/booking.service';

@Component({
  selector: 'app-booking-history',
  imports: [RouterLink],
  templateUrl: './booking-history.html',
  styleUrl: './booking-history.css',
})
export class BookingHistory implements OnInit {
  private readonly bookingService = inject(BookingService);

  readonly bookings = signal<Booking[]>([]);
  readonly loading = signal(true);
  readonly errorMessage = signal('');

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loading.set(true);
    this.errorMessage.set('');
    this.bookingService.getHistory().subscribe({
      next: (bookings) => {
        this.bookings.set(bookings);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Booking history could not be loaded.');
        this.loading.set(false);
      },
    });
  }

  cancel(booking: Booking): void {
    if (!window.confirm(`Cancel booking #${booking.id}?`)) {
      return;
    }

    this.bookingService.cancel(booking.id).subscribe({
      next: () => this.load(),
      error: () => this.errorMessage.set('Booking could not be cancelled.'),
    });
  }
}
