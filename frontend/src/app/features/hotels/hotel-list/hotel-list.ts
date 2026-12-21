import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';

import { Amenity, Hotel } from '../models/hotel.models';
import { HotelSearchService } from '../services/hotel-search.service';

@Component({
  selector: 'app-hotel-list',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './hotel-list.html',
  styleUrl: './hotel-list.css',
})
export class HotelList implements OnInit {
  private readonly searchService = inject(HotelSearchService);
  private readonly route = inject(ActivatedRoute);
  private readonly formBuilder = inject(FormBuilder);

  readonly hotels = signal<Hotel[]>([]);
  readonly amenities = signal<Amenity[]>([]);
  readonly loading = signal(true);
  readonly errorMessage = signal('');
  checkIn = '';
  checkOut = '';

  readonly filters = this.formBuilder.nonNullable.group({
    location: '',
    min_price: 0,
    max_price: 100000,
    min_capacity: 1,
  });

  selectedAmenityIds = new Set<number>();

  ngOnInit(): void {
    const location = this.route.snapshot.queryParamMap.get('location') ?? '';
    this.checkIn = this.route.snapshot.queryParamMap.get('check_in') ?? '';
    this.checkOut = this.route.snapshot.queryParamMap.get('check_out') ?? '';
    this.filters.patchValue({ location });

    this.searchService.getAmenities().subscribe({
      next: (amenities) => this.amenities.set(amenities),
      error: () => this.errorMessage.set('Amenities could not be loaded.'),
    });

    this.search();
  }

  toggleAmenity(id: number, checked: boolean): void {
    if (checked) {
      this.selectedAmenityIds.add(id);
    } else {
      this.selectedAmenityIds.delete(id);
    }
  }

  search(): void {
    const values = this.filters.getRawValue();
    this.loading.set(true);
    this.errorMessage.set('');

    this.searchService.search({
      location: values.location,
      min_price: values.min_price > 0 ? values.min_price : undefined,
      max_price: values.max_price < 100000 ? values.max_price : undefined,
      min_capacity: values.min_capacity > 1 ? values.min_capacity : undefined,
      amenity_ids: [...this.selectedAmenityIds],
    }).subscribe({
      next: (hotels) => {
        this.hotels.set(hotels);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Hotels could not be loaded. Check that the backend is running.');
        this.loading.set(false);
      },
    });
  }

  reset(): void {
    this.filters.reset({ location: '', min_price: 0, max_price: 100000, min_capacity: 1 });
    this.selectedAmenityIds.clear();
    this.search();
  }
}
