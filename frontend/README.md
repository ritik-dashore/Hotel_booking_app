# Frontend

Angular foundation for the AI-powered hotel booking marketplace.

## Feature structure

- `src/app/core/`: application-wide services and configuration
- `src/app/shared/`: reusable UI and utilities
- `src/app/features/auth/`: authentication
- `src/app/features/hotels/`: hotel discovery
- `src/app/features/bookings/`: booking management
- `src/app/features/hotel-dashboard/`: hotel owner tools
- `src/app/features/ai-support/`: AI customer support
- `src/app/pages/home/`: basic application home page

This initial setup contains routing, the home page, and JWT authentication.

## Authentication

- `/login` - customer or hotel-owner sign in
- `/register` - create customer or hotel-owner account

The auth service stores the JWT in `localStorage` and attaches it with `Authorization: Bearer <token>` through the Angular HTTP interceptor.

The API base URL is `http://127.0.0.1:8100/api/auth` for Docker Compose. Update `auth.service.ts` if the backend runs on another host or port.


## Development server

To start a local development server, run:

```bash
ng serve
```

Once the server is running, open your browser and navigate to `http://localhost:4200/`. The application will automatically reload whenever you modify any of the source files.

## Code scaffolding

Angular CLI includes powerful code scaffolding tools. To generate a new component, run:

```bash
ng generate component component-name
```

For a complete list of available schematics (such as `components`, `directives`, or `pipes`), run:

```bash
ng generate --help
```

## Building

To build the project run:

```bash
ng build
```

This will compile your project and store the build artifacts in the `dist/` directory. By default, the production build optimizes your application for performance and speed.

## Running unit tests

To execute unit tests with the [Vitest](https://vitest.dev/) test runner, use the following command:

```bash
ng test
```

## Running end-to-end tests

For end-to-end (e2e) testing, run:

```bash
ng e2e
```

Angular CLI does not come with an end-to-end testing framework by default. You can choose one that suits your needs.

## Additional Resources

For more information on using the Angular CLI, including detailed command references, visit the [Angular CLI Overview and Command Reference](https://angular.dev/tools/cli) page.
