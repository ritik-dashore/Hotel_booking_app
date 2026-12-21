import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';

import { Amenity, Hotel } from '../models/hotel.models';
import { Room, RoomAvailability } from '../models/room.models';
import { HotelDetailService } from '../services/hotel-detail.service';

@Component({
  selector: 'app-hotel-detail',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './hotel-detail.html',
  styleUrl: './hotel-detail.css',
})
export class HotelDetail implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly detailService = inject(HotelDetailService);
  private readonly formBuilder = inject(FormBuilder);

  readonly hotel = signal<Hotel | null>(null);
  readonly rooms = signal<Room[]>([]);
  readonly amenities = signal<Amenity[]>([]);
  readonly loading = signal(true);
  readonly errorMessage = signal('');
  readonly availability = signal<RoomAvailability | null>(null);
  readonly availabilityLoading = signal(false);
  readonly availabilityAttempted = signal(false);
  readonly today = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);

  readonly availabilityForm = this.formBuilder.nonNullable.group({
    check_in: ['', Validators.required],
    check_out: ['', Validators.required],
    rooms_requested: [1, [Validators.required, Validators.min(1)]],
  });

  selectedRoomId: number | null = null;

  ngOnInit(): void {
    const hotelId = Number(this.route.snapshot.paramMap.get('id'));
    this.availabilityForm.patchValue({
      check_in: this.route.snapshot.queryParamMap.get('check_in') ?? '',
      check_out: this.route.snapshot.queryParamMap.get('check_out') ?? '',
    });

    if (!Number.isInteger(hotelId) || hotelId <= 0) {
      this.errorMessage.set('Invalid hotel selection.');
      this.loading.set(false);
      return;
    }

    forkJoin({
      hotel: this.detailService.getHotel(hotelId),
      rooms: this.detailService.getRooms(hotelId),
      amenities: this.detailService.getAmenities(hotelId),
    }).subscribe({
      next: ({ hotel, rooms, amenities }) => {
        this.hotel.set(hotel);
        this.rooms.set(rooms);
        this.amenities.set(amenities);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Hotel details could not be loaded.');
        this.loading.set(false);
      },
    });
  }

  invalidateAvailability(): void {
    this.availability.set(null);
    this.selectedRoomId = null;
    this.availabilityLoading.set(false);
    this.errorMessage.set('');
    this.availabilityRequestId += 1;
  }

  private availabilityRequestId = 0;

  checkAvailability(room: Room): void {
    this.availabilityAttempted.set(true);
    this.errorMessage.set('');

    if (this.availabilityForm.invalid) {
      this.availabilityForm.markAllAsTouched();
      return;
    }

    const hotel = this.hotel();
    if (!hotel) {
      return;
    }

    const dates = this.availabilityForm.getRawValue();
    if (dates.check_in < this.today) {
      return;
    }
    if (dates.check_out <= dates.check_in) {
      return;
    }

    const requestId = ++this.availabilityRequestId;
    this.availabilityLoading.set(true);
    this.availability.set(null);
    this.selectedRoomId = room.id;

    this.detailService.checkAvailability(
      hotel.id,
      room.id,
      dates.check_in,
      dates.check_out,
      dates.rooms_requested,
    ).subscribe({
      next: (availability) => {
        if (requestId !== this.availabilityRequestId) {
          return;
        }
        this.availability.set(availability);
        this.availabilityLoading.set(false);
      },
      error: () => {
        if (requestId !== this.availabilityRequestId) {
          return;
        }
        this.availability.set(null);
        this.availabilityLoading.set(false);
        this.errorMessage.set('Availability could not be checked.');
      },
    });
  }
}
