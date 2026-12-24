# AI-Powered Hotel Booking Marketplace

A learning-focused hotel marketplace built as a modular monolith. It combines a conventional booking application with a **RAG-powered generative AI assistant** and a **LangGraph agent** that can use backend tools to help customers search, book, cancel, check refunds, and contact hotel staff.

## What is included

- **Hotel owners:** register, manage hotel and room information, review bookings, and upload hotel policy documents (PDF, DOCX, TXT).
- **Customers:** register, search and filter hotels/rooms, check availability, book, cancel, and use staff chat.
- **RAG:** extract and chunk uploaded policy documents, create Gemini embeddings, store chunks in Qdrant, and retrieve them with hotel-specific filtering.
- **Generative AI:** Gemini answers policy and support questions using retrieved hotel context.
- **Agentic AI:** LangGraph tools call backend services for hotel/room search, availability, bookings, booking details, cancellation, refund status, and staff handoff. Booking/cancellation require customer confirmation.
- **Local-first infrastructure:** SQLite, local upload storage, Docker Compose, and Qdrant. Payments/refunds are simulated; no payment gateway or cloud file storage is configured.

## Repository layout

- `backend/` — FastAPI, SQLAlchemy, SQLite, JWT, RAG, and LangGraph agent.
- `frontend/` — Angular single-page application.
- `docker-compose.yml` — backend, frontend, and Qdrant services with persistent data volumes.
- `PROJECT_PROGRESS.md` — implementation status and remaining work.

## Quick start with Docker Compose

### Prerequisites

- Docker Desktop (or Docker Engine) with the Docker Compose plugin.
- A Gemini API key for AI chat, RAG, and agent features. Standard hotel/search/booking APIs can run without it.
- For non-Docker development: Python 3.14 and Node.js 22+.

### Configure and start

From the repository root:

```bash
cp .env.example .env
```

Edit `.env`. Replace the JWT placeholder with a private random secret; on macOS/Linux, generate one with:

```bash
openssl rand -hex 32
```

Paste the generated value as `JWT_SECRET_KEY` in `.env`. Set `GEMINI_API_KEY` to enable Gemini features. Do not commit `.env` or share your API key.

Build and start all services:

```bash
docker compose up --build -d
docker compose ps
```

Compose waits for Qdrant to become healthy before starting the API, and for the API health check before starting the frontend.

| Service | URL |
| --- | --- |
| Angular application | http://localhost:4200 |
| FastAPI health | http://localhost:8100/api/health |
| FastAPI Swagger docs | http://localhost:8100/docs |
| Qdrant dashboard | http://localhost:6333/dashboard |

The Angular app routes `/api` requests through its Nginx proxy to the backend. For first use, register an account and choose the customer or hotel-owner role. An owner can create a hotel and upload policy documents; customers can search hotels and use the booking/support features.

Useful commands:

```bash
docker compose logs -f backend
docker compose logs -f frontend
docker compose stop
docker compose up -d
docker compose down
```

SQLite data, uploaded documents, and Qdrant vectors persist in the named volumes `sqlite_data`, `upload_data`, and `qdrant_data`. **`docker compose down -v` deletes these volumes and the data stored in them.**

## Local development

Docker is still needed for Qdrant. First create the root `.env` as described above; Compose reads it even when only starting Qdrant. Set the same private `JWT_SECRET_KEY` in `backend/.env` for direct local API development.

Start Qdrant from the repository root:

```bash
docker compose up -d qdrant
```

### Backend

In a terminal:

```bash
cd backend
cp .env.example .env
```

Set a private `JWT_SECRET_KEY` in `backend/.env`. Add `GEMINI_API_KEY` if you want to use Gemini, RAG, or agent features. The local defaults point SQLite at `backend/hotel_booking.db`, uploads at `backend/uploads`, and Qdrant at `http://localhost:6333`.

Then install and run:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

The API is available at http://localhost:8000; Swagger docs are at http://localhost:8000/docs.

### Frontend

In another terminal:

```bash
cd frontend
npm ci
npm start
```

Open http://localhost:4200. Angular's development server proxies `/api` requests to `http://127.0.0.1:8000`.

## Tests and build

```bash
(cd backend && .venv/bin/pytest -q)
(cd frontend && npm test -- --watch=false)
(cd frontend && npm run build)
```

Backend setup, API details, and RAG/agent usage are documented in [backend/README.md](backend/README.md). Frontend routes and development notes are in [frontend/README.md](frontend/README.md).
