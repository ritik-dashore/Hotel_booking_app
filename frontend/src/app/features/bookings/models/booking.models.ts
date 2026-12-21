export type BookingStatus = 'confirmed' | 'cancelled';
export type RefundStatus = 'none' | 'pending' | 'completed';

export interface BookingCreate {
  hotel_id: number;
  room_id: number;
  check_in: string;
  check_out: string;
  rooms_booked: number;
}

export interface Booking {
  id: number;
  customer_id: number;
  room_id: number;
  check_in: string;
  check_out: string;
  rooms_booked: number;
  status: BookingStatus;
  hotel_name: string;
  room_name: string;
  room_category: string;
  total_price: string | number;
  cancelled_at: string | null;
  refund_status: RefundStatus;
  refund_amount: string | number;
}

export interface RefundStatusResponse {
  booking_id: number;
  booking_status: BookingStatus;
  refund_status: RefundStatus;
  refund_amount: string | number;
  cancelled_at: string | null;
}
