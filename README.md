# AI-Powered Hotel Booking Marketplace

## Project structure

- `backend/`: FastAPI API with SQLAlchemy/SQLite, JWT authentication, hotels, rooms, amenities, availability, bookings, cancellations, simulated refunds, and owner hotel-document upload and text extraction.
- `frontend/`: Angular UI for authentication, hotel discovery, availability, bookings, and the owner dashboard.
- `PROJECT_PROGRESS.md`: implementation status, API inventory, and pending work.

## Backend

See [backend/README.md](backend/README.md) for installation, run, and test commands.

## Local development

Run the backend on port `8000`:

```bash
cd backend
cp .env.example .env
source .venv/bin/activate
uvicorn app.main:app --reload
```

In another terminal, start the frontend:

```bash
cd frontend
npm install
npm start
```

Open `http://localhost:4200/`. The Angular development server proxies `/api` requests to the local backend.

## Docker

Set `JWT_SECRET_KEY` in the environment or a root `.env` file before deployment. The fallback in Compose is only for local learning.

```bash
docker compose up --build -d
```

Services:

- Frontend: `http://localhost:4200`
- Backend: `http://localhost:8100/api/health`
- Qdrant: `http://localhost:6333/dashboard`

Persistent volumes: `sqlite_data`, `upload_data`, and `qdrant_data`. The frontend Nginx server proxies `/api` to the backend container so API calls stay same-origin.

Hotel-owner documents (PDF, DOCX, TXT; 10 MiB default limit) are stored in the `upload_data` volume for Docker, or `backend/uploads` for local development. Text is extracted during upload and saved in SQLite. Owners can retrieve extracted text through the document text API. Text cleaning, recursive character chunking, and a Gemini embedding service are implemented; vector persistence/search in Qdrant and RAG responses are not implemented yet. Set `GEMINI_API_KEY` in `backend/.env` for local embedding calls, or in the root `.env` for Docker Compose.

## Verification

```bash
(cd backend && .venv/bin/pytest -q)
(cd frontend && npm test -- --watch=false)
(cd frontend && npm run build)
```
