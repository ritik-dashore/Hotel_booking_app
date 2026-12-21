export interface Hotel {
  id: number;
  owner_id: number;
  name: string;
  location: string;
  description: string | null;
}

export interface HotelSearchFilters {
  location?: string;
  min_price?: number;
  max_price?: number;
  min_capacity?: number;
  amenity_ids?: number[];
}

export interface Amenity {
  id: number;
  name: string;
}
