import { Routes } from '@angular/router';
import { Home } from './pages/home/home';
import { Login } from './features/auth/login/login';
import { Register } from './features/auth/register/register';
import { HotelList } from './features/hotels/hotel-list/hotel-list';
import { HotelDetail } from './features/hotels/hotel-detail/hotel-detail';
import { BookingForm } from './features/bookings/booking-form/booking-form';
import { BookingConfirmation } from './features/bookings/confirmation/confirmation';
import { BookingHistory } from './features/bookings/booking-history/booking-history';
import { HotelDashboard } from './features/hotel-dashboard/hotel-dashboard';
import { ownerGuard } from './core/auth/owner.guard';
import { authGuard } from './core/auth/auth.guard';
import { SupportChat } from './features/support-chat/support-chat';
import { StaffChat } from './features/staff-chat/staff-chat';

export const routes: Routes = [
  { path: '', component: Home, title: 'Hotel Marketplace' },
  { path: 'login', component: Login, title: 'Sign in' },
  { path: 'register', component: Register, title: 'Create account' },
  { path: 'hotels', component: HotelList, title: 'Find hotels' },
  { path: 'hotels/:id/support', component: SupportChat, title: 'AI hotel support' },
  { path: 'staff-chat', component: StaffChat, title: 'Hotel staff chat', canActivate: [authGuard] },
  { path: 'staff-chat/:conversationId', component: StaffChat, title: 'Hotel staff chat', canActivate: [authGuard] },
  { path: 'hotels/:id', component: HotelDetail, title: 'Hotel details' },
  { path: 'bookings/new', component: BookingForm, title: 'Create booking' },
  { path: 'bookings', component: BookingHistory, title: 'My bookings' },
  { path: 'bookings/:id/confirmation', component: BookingConfirmation, title: 'Booking confirmation' },
  { path: 'owner/dashboard', component: HotelDashboard, title: 'Owner dashboard', canActivate: [ownerGuard] },
  { path: '**', redirectTo: '' },
];
