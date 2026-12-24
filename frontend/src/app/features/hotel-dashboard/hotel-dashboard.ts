import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';

import { Booking } from '../bookings/models/booking.models';
import { Hotel } from '../hotels/models/hotel.models';
import { Room } from '../hotels/models/room.models';
import { HotelDocument } from './hotel-document.models';
import { HotelDashboardService } from './hotel-dashboard.service';

@Component({
  selector: 'app-hotel-dashboard',
  imports: [DatePipe, ReactiveFormsModule, RouterLink],
  templateUrl: './hotel-dashboard.html',
  styleUrl: './hotel-dashboard.css',
})
export class HotelDashboard implements OnInit {
  private readonly dashboardService = inject(HotelDashboardService);
  private readonly formBuilder = inject(FormBuilder);

  readonly hotels = signal<Hotel[]>([]);
  readonly rooms = signal<Room[]>([]);
  readonly bookings = signal<Booking[]>([]);
  readonly documents = signal<HotelDocument[]>([]);
  readonly activeTab = signal<'hotels' | 'rooms' | 'bookings' | 'documents'>('hotels');
  readonly selectedHotelId = signal<number | null>(null);
  readonly loading = signal(false);
  readonly documentsLoading = signal(false);
  readonly uploadingDocument = signal(false);
  readonly errorMessage = signal('');

  readonly hotelForm = this.formBuilder.nonNullable.group({
    name: ['', [Validators.required, Validators.minLength(2)]],
    location: ['', [Validators.required, Validators.minLength(2)]],
    description: '',
  });

  readonly roomForm = this.formBuilder.nonNullable.group({
    name: ['', [Validators.required, Validators.minLength(2)]],
    category: ['', [Validators.required, Validators.minLength(2)]],
    capacity: [2, [Validators.required, Validators.min(1)]],
    quantity: [1, [Validators.required, Validators.min(1)]],
    price_per_night: [5000, [Validators.required, Validators.min(1)]],
  });

  ngOnInit(): void {
    this.loadHotels();
  }

  setTab(tab: 'hotels' | 'rooms' | 'bookings' | 'documents'): void {
    this.activeTab.set(tab);
    const hotelId = this.selectedHotelId();
    if (tab === 'documents' && hotelId !== null) {
      this.loadDocuments(hotelId);
    }
  }

  loadHotels(): void {
    this.loading.set(true);
    this.errorMessage.set('');
    this.dashboardService.getMyHotels().subscribe({
      next: (hotels) => {
        this.hotels.set(hotels);
        if (hotels.length && this.selectedHotelId() === null) {
          this.selectHotel(hotels[0].id);
        } else if (this.selectedHotelId() !== null && !hotels.some((hotel) => hotel.id === this.selectedHotelId())) {
          this.selectedHotelId.set(hotels[0]?.id ?? null);
          if (hotels.length) {
            this.selectHotel(hotels[0].id);
          } else {
            this.rooms.set([]);
            this.bookings.set([]);
            this.documents.set([]);
          }
        } else {
          this.loading.set(false);
        }
      },
      error: () => {
        this.errorMessage.set('Hotels could not be loaded. Sign in with a hotel-owner account.');
        this.loading.set(false);
      },
    });
  }

  selectHotel(hotelId: number): void {
    this.selectedHotelId.set(hotelId);
    this.loadRooms(hotelId);
    this.loadBookings(hotelId);
    if (this.activeTab() === 'documents') {
      this.loadDocuments(hotelId);
    }
  }

  loadDocuments(hotelId: number): void {
    this.documentsLoading.set(true);
    this.dashboardService.getDocuments(hotelId).subscribe({
      next: (documents) => {
        this.documents.set(documents);
        this.documentsLoading.set(false);
      },
      error: () => {
        this.errorMessage.set('Hotel documents could not be loaded.');
        this.documentsLoading.set(false);
      },
    });
  }

  uploadDocument(event: Event): void {
    const input = event.target;
    if (!(input instanceof HTMLInputElement) || !input.files?.length) {
      return;
    }

    const hotelId = this.selectedHotelId();
    if (hotelId === null) {
      return;
    }

    this.uploadingDocument.set(true);
    this.errorMessage.set('');
    this.dashboardService.uploadDocument(hotelId, input.files[0]).subscribe({
      next: (document) => {
        this.documents.update((documents) => [document, ...documents]);
        this.uploadingDocument.set(false);
        input.value = '';
      },
      error: () => {
        this.errorMessage.set('Document upload failed. Use PDF, DOCX, or TXT up to 10 MiB.');
        this.uploadingDocument.set(false);
      },
    });
  }

  loadRooms(hotelId: number): void {
    this.dashboardService.getRooms(hotelId).subscribe({
      next: (rooms) => this.rooms.set(rooms),
      error: () => this.errorMessage.set('Rooms could not be loaded.'),
    });
  }

  loadBookings(hotelId: number): void {
    this.dashboardService.getBookings(hotelId).subscribe({
      next: (bookings) => {
        this.bookings.set(bookings);
        this.loading.set(false);
      },
      error: () => {
        this.bookings.set([]);
        this.loading.set(false);
      },
    });
  }

  createHotel(): void {
    if (this.hotelForm.invalid) {
      this.hotelForm.markAllAsTouched();
      return;
    }
    this.dashboardService.createHotel(this.hotelForm.getRawValue()).subscribe({
      next: () => {
        this.hotelForm.reset({ name: '', location: '', description: '' });
        this.loadHotels();
      },
      error: () => this.errorMessage.set('Hotel could not be created.'),
    });
  }

  deleteHotel(hotel: Hotel): void {
    if (!window.confirm(`Delete ${hotel.name}?`)) return;
    this.dashboardService.deleteHotel(hotel.id).subscribe({
      next: () => {
        this.selectedHotelId.set(null);
        this.loadHotels();
      },
      error: () => this.errorMessage.set('Hotel could not be deleted.'),
    });
  }

  createRoom(): void {
    const hotelId = this.selectedHotelId();
    if (!hotelId || this.roomForm.invalid) {
      this.roomForm.markAllAsTouched();
      return;
    }
    this.dashboardService.createRoom(hotelId, this.roomForm.getRawValue()).subscribe({
      next: () => {
        this.roomForm.reset({ name: '', category: '', capacity: 2, quantity: 1, price_per_night: 5000 });
        this.loadRooms(hotelId);
      },
      error: () => this.errorMessage.set('Room could not be created.'),
    });
  }

  deleteRoom(room: Room): void {
    const hotelId = this.selectedHotelId();
    if (!hotelId || !window.confirm(`Delete ${room.name}?`)) return;
    this.dashboardService.deleteRoom(hotelId, room.id).subscribe({
      next: () => this.loadRooms(hotelId),
      error: () => this.errorMessage.set('Room could not be deleted.'),
    });
  }
}
