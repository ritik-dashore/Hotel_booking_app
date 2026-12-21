# Hotel_booking_app
# AI-Powered Hotel Booking Marketplace

## Project structure

- `backend/`: FastAPI foundation for authentication, booking, RAG, and agentic AI modules.
- `frontend/`: Angular foundation with feature-based application structure.

## Backend

See [backend/README.md](backend/README.md) for installation, run, and test commands.

## Frontend

```bash
cd frontend
npm install
npm start
```

Open `http://127.0.0.1:4200/`. Use `npm run build` for a production build.

## Docker

```bash
docker compose up --build -d
```

Services:

- Frontend: `http://localhost:4200`
- Backend: `http://localhost:8100/api/health`
- Qdrant: `http://localhost:6333/dashboard`

Persistent volumes: `sqlite_data`, `upload_data`, and `qdrant_data`.
