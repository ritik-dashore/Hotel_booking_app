export interface Room {
  id: number;
  hotel_id: number;
  name: string;
  category: string;
  capacity: number;
  quantity: number;
  price_per_night: string | number;
}

export interface RoomAvailability {
  hotel_id: number;
  room_id: number;
  check_in: string;
  check_out: string;
  rooms_requested: number;
  available: boolean;
  available_quantity: number;
}
