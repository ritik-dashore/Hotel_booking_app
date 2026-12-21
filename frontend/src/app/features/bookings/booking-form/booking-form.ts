import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { BookingService } from '../services/booking.service';

@Component({
  selector: 'app-booking-form',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './booking-form.html',
  styleUrl: './booking-form.css',
})
export class BookingForm implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly formBuilder = inject(FormBuilder);
  private readonly bookingService = inject(BookingService);

  readonly loading = signal(false);
  readonly errorMessage = signal('');
  readonly confirmed = signal(false);
  readonly submitAttempted = signal(false);
  readonly today = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

  readonly form = this.formBuilder.nonNullable.group({
    hotel_id: [0, [Validators.required, Validators.min(1)]],
    room_id: [0, [Validators.required, Validators.min(1)]],
    hotel_name: '',
    room_name: '',
    check_in: ['', Validators.required],
    check_out: ['', Validators.required],
    rooms_booked: [1, [Validators.required, Validators.min(1)]],
  });

  ngOnInit(): void {
    const query = this.route.snapshot.queryParamMap;
    this.form.patchValue({
      hotel_id: Number(query.get('hotel_id') ?? 0),
      room_id: Number(query.get('room_id') ?? 0),
      hotel_name: query.get('hotel_name') ?? '',
      room_name: query.get('room_name') ?? '',
      check_in: query.get('check_in') ?? '',
      check_out: query.get('check_out') ?? '',
      rooms_booked: Number(query.get('rooms_requested') ?? 1),
    });
  }

  bookingDetailsChanged(): void {
    this.confirmed.set(false);
    this.errorMessage.set('');
  }

  submit(): void {
    this.submitAttempted.set(true);
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }

    const values = this.form.getRawValue();
    if (values.check_in < this.today) {
      return;
    }
    if (values.check_out <= values.check_in) {
      return;
    }

    this.loading.set(true);
    this.errorMessage.set('');

    this.bookingService.create({
      hotel_id: values.hotel_id,
      room_id: values.room_id,
      check_in: values.check_in,
      check_out: values.check_out,
      rooms_booked: values.rooms_booked,
    }).subscribe({
      next: (booking) => {
        this.loading.set(false);
        void this.router.navigate(['/bookings', booking.id, 'confirmation']);
      },
      error: (error) => {
        this.loading.set(false);
        this.confirmed.set(false);
        if (error.status === 409) {
          this.errorMessage.set('Those rooms are no longer available for the selected dates.');
        } else if (error.status === 401 || error.status === 403) {
          void this.router.navigate(['/login'], {
            queryParams: { returnUrl: this.router.url },
          });
        } else {
          this.errorMessage.set('Booking could not be created.');
        }
      },
    });
  }
}
