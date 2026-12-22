# Angular Frontend

The current frontend includes authentication, hotel search and details, room availability checks, customer booking flows, and an initial hotel-owner dashboard.

## Routes

- `/login` - customer or hotel-owner sign in
- `/register` - create customer or hotel-owner account
- `/hotels` - hotel search by location, nightly price, guest capacity, and amenities
- `/hotels/:id` - hotel details, rooms, and date-based availability
- `/bookings/new` - customer booking confirmation
- `/bookings` - customer booking history and cancellation
- `/owner/dashboard` - owner hotel/room management, booking view, and hotel document uploads

The auth service stores the JWT in `localStorage` and attaches it with the `Authorization: Bearer` header through the Angular HTTP interceptor.

All frontend services use the relative `/api` base URL. `ng serve` proxies API requests to `http://127.0.0.1:8000` using `proxy.conf.json`; the Docker Nginx server proxies them to the Compose backend service. This keeps local and Docker API routing consistent without embedding host ports in the services.

## Development server

Start the backend separately on port `8000` using the instructions in [../backend/README.md](../backend/README.md), then run:

```bash
npm start
```

Open `http://localhost:4200/`.

## Build

```bash
npm run build
```

## Tests

```bash
npm test -- --watch=false
```
