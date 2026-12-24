# Project Progress

## Current status

Modules 1 and 2 are implemented. Module 3 frontend flows are implemented through hotel search, customer booking, an initial hotel-owner dashboard, and a hotel-specific AI support chat. The owner dashboard still needs additional management screens before Module 3.5 can be considered fully complete. Modules 4.1 through 4.9 and the LangGraph/Gemini conversational agent foundation, SQLite-backed conversation management, search and booking-management tools, RAG retrieval, and persistent hotel-staff handoff are implemented; remaining integration and UI work is tracked below.

## Completed work

### Module 1 - Project setup

- FastAPI application and health endpoint.
- Angular application with routing and shared HTTP setup.
- SQLite connection using SQLAlchemy.
- Docker Compose services for backend, frontend, and Qdrant with persistent volumes.
- Local development and Docker API routing use `/api`; Angular dev server and Nginx proxy requests to the backend.

### Module 2 - Traditional backend

- SQLAlchemy models for users, hotels, rooms, amenities, and bookings.
- JWT registration/login and role-protected endpoints.
- Hotel, room, and amenity CRUD APIs.
- Hotel search filters for location, nightly price, guest capacity, and amenities.
- Date-overlap room availability checks.
- Customer booking history/details/creation, cancellations, and simulated refunds.
- Backend test suite currently passes.

### Module 3 - Angular frontend

- **3.1 Authentication UI:** customer/hotel-owner registration and login, JWT interceptor, and owner route guard.
- **3.2 Hotel listing and search:** location, price, capacity, and amenity filters.
- **3.3 Hotel details and availability:** room listing, date/room validation, and availability request.
- **3.4 Booking and cancellation UI:** explicit booking confirmation, booking details/history, cancellation, and refund status.
- **3.5 Owner dashboard (partial):** owner hotel and room creation/deletion, hotel selection, and hotel booking list.
- **6.1 AI support chat UI:** customers can open hotel-specific support from the hotel details page. Angular now sends messages to the LangGraph `/api/agent/chat` endpoint, supplies hotel context, and reuses the returned conversation UUID for follow-up turns. Authenticated requests use the existing JWT interceptor; the chat displays retryable API errors.
- **6.3 Customer-hotel staff chat:** customers start chats from hotel details and can see/reply in their staff inbox; owners use the same protected inbox for their hotels. Threads poll for new messages, show status, and allow either participant to close an open conversation.
- **4.1 Document upload/local storage:** hotel owners can upload PDF, DOCX, and TXT documents for hotels they own using the dashboard; metadata is stored in SQLite and files are written to local upload storage. Uploads are limited to 10 MiB by default.
- **4.2 Document text extraction:** PDF, DOCX, and UTF-8 TXT text is extracted during upload and persisted in SQLite. Owners can retrieve extracted text through an owner-only API endpoint. Invalid, encrypted, or textless documents are rejected; pre-existing documents are extracted lazily when requested.
- **4.3 Text cleaning and recursive character splitting:** extracted text can be cleaned of control characters and excess whitespace while preserving paragraphs, then split into overlapping chunks using LangChain's recursive character splitter. Defaults are 1,000 characters with 200 characters of overlap.
- **4.4 Gemini embeddings:** backend service generates ordered `gemini-embedding-001` vectors for text batches using `RETRIEVAL_DOCUMENT` or `RETRIEVAL_QUERY`, defaulting to 768 dimensions and 32 inputs per API call. Credentials come from `GEMINI_API_KEY`.
- **4.5 Qdrant collection setup:** backend connects to Qdrant at startup and creates the configured `hotel_documents` collection with cosine distance and the configured Gemini vector dimension. Existing mismatched collection configurations stop startup instead of being destructively replaced. Compose waits for Qdrant health; local backend development requires Qdrant to be started separately.
- **4.6 Hotel-specific chunk storage:** uploads are cleaned/split, embedded with Gemini, and upserted into Qdrant with `hotel_id`, `document_id`, `chunk_index`, and chunk text payload metadata. Deterministic point IDs make document reindexing idempotent. Owners can reindex older uploads through an owner-only endpoint.
- **4.7 Hotel-specific similarity search:** customer policy queries are embedded with Gemini's `RETRIEVAL_QUERY` task type and searched in Qdrant using a `hotel_id` filter. The public search endpoint returns the best-matching chunks and scores, with validated query/limit input and service-unavailable handling for Gemini/Qdrant failures.
- **4.8 RAG prompt and answer generation:** retrieved passages and the customer question are serialized into a structured prompt with source IDs. Gemini is instructed to answer only from policy excerpts, avoid inventing details, treat question/context as data, and disclose missing or conflicting policy details. `GEMINI_GENERATION_MODEL` selects the generation model; empty retrieval returns a fixed no-policy-found response without invoking Gemini.
- **4.9 RAG API and tests:** `POST /api/hotels/{hotel_id}/documents/answer` returns the generated answer and its retrieved source passages. An API-level workflow test covers query embedding, Qdrant hotel filtering, prompt construction, mocked Gemini generation, and source serialization; tests also cover empty retrieval, validation, and API error responses.
- **5.1-5.3 Basic agent foundation:** added typed `AgentState`, a Gemini chat model, and a LangGraph with an assistant node plus conditional routing to a tool node or graph end.
- **5.2 Conversation management:** LangGraph checkpoints conversation messages in the configured SQLite database. `POST /api/agent/chat` creates a thread or continues it using a `conversation_id`; GET returns its history and DELETE removes it. Tests verify persistence after reopening the SQLite database.
- **5.4 Hotel search tool:** the agent can search hotels through the existing `list_hotels` service using location, nightly price range, minimum room capacity, and amenity IDs. Results include matching room details and are capped at 10 hotels; graph tests verify the tool call and conditional route.
- **5.5 Room search and availability tools:** the agent can search individual rooms by location, nightly price, capacity, category, and hotel amenity IDs. Results include hotel/room IDs. A separate availability tool checks requested dates and room count through the existing availability service, counting overlapping confirmed bookings; it does not reserve inventory.
- **5.6 Booking creation tool:** authenticated customers can ask the agent to create a booking. The tool first returns a priced quote; the backend requires a matching quote in conversation state and a clear confirmation in the latest customer message before creating the booking. It rechecks availability and calls the existing booking service. Anonymous chat remains available without access to the booking tool.
- **5.7 Booking details, cancellation, and refund status tools:** authenticated customers can retrieve details and refund status only for their own booking IDs. Cancellation first returns a booking/refund preview and leaves the booking unchanged; a separate explicit confirmation must match that exact preview before the existing cancellation service is called. Ownership, cancellation eligibility, refund calculation, and status handling reuse the booking service.
- **5.8 RAG policy retrieval tool:** the agent can retrieve relevant passages for one hotel ID using the existing Gemini-embedding and hotel-filtered Qdrant search service. It returns document/chunk sources for grounded answers, reports missing policy passages distinctly, and does not ask the model to invent or answer policies without retrieved source text.
- **5.9 Confirmation and human handoff:** booking and cancellation actions retain their matching-quote and explicit-confirmation safeguards. Authenticated customers can ask the agent to open or reuse a hotel-specific staff conversation, or start one directly from the hotel page; the handoff message includes the reason and recent context. Protected customer/owner APIs support starting, listing, exchanging messages, and closing threads with role/ownership checks.
- **5.10 Agent errors and end-to-end tests:** malformed/empty graph responses are rejected, unexpected invocation and checkpoint failures are logged and surfaced as sanitized HTTP 503 responses, and tool exceptions are logged and converted to non-sensitive failure messages that prohibit success claims. Tests cover these error paths and missing configuration. An authenticated FastAPI-to-LangGraph integration test exercises room search, date availability, booking quote, and explicit-confirmation creation using isolated SQLite and deterministic model/checkpointer substitutes; no live Gemini or Qdrant calls are made. Staff handoff and permission tests remain covered separately.

## Important files

- Backend entry/config: `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/database/session.py`
- Backend models: `backend/app/models/`
- Hotel documents: `backend/app/models/hotel_document.py`, `backend/app/schemas/hotel_document.py`
- Backend API routes: `backend/app/api/routes/`
- Hotel document upload API: `backend/app/api/routes/hotel_documents.py`
- Backend business logic: `backend/app/services/`
- Local document storage: `backend/app/services/document_storage.py`
- Document text cleaning and chunking: `backend/app/services/document_text_processing.py`
- Gemini embedding generation: `backend/app/services/gemini_embeddings.py`
- Qdrant collection initialization: `backend/app/services/qdrant_vector_store.py`
- Backend tests: `backend/tests/`
- Frontend routing and app setup: `frontend/src/app/app.routes.ts`, `frontend/src/app/app.config.ts`
- Frontend auth: `frontend/src/app/core/auth/`
- Frontend hotel search/details: `frontend/src/app/features/hotels/`
- Frontend booking flows: `frontend/src/app/features/bookings/`
- Frontend owner dashboard: `frontend/src/app/features/hotel-dashboard/`
- Shared frontend API base: `frontend/src/app/core/api.ts`
- Local API proxy: `frontend/proxy.conf.json`
- Docker API proxy: `frontend/nginx.conf`
- Compose configuration: `docker-compose.yml`

## API endpoints

All endpoints are prefixed with `/api`.

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| GET | `/health` | Public | Health check |
| POST | `/auth/register` | Public | Register customer or hotel owner |
| POST | `/auth/login` | Public | Login and receive JWT |
| GET | `/hotels` | Public | Search hotels by location, price, capacity, amenities |
| GET | `/hotels/mine` | Hotel owner | List the authenticated owner's hotels |
| GET | `/hotels/{hotel_id}` | Public | Hotel details |
| POST | `/hotels` | Hotel owner | Create hotel |
| PUT | `/hotels/{hotel_id}` | Owning hotel owner | Update hotel |
| DELETE | `/hotels/{hotel_id}` | Owning hotel owner | Delete hotel |
| GET | `/hotels/{hotel_id}/rooms` | Public | List hotel rooms |
| POST | `/hotels/{hotel_id}/rooms` | Hotel owner | Create room |
| PUT | `/hotels/{hotel_id}/rooms/{room_id}` | Owning hotel owner | Update room |
| DELETE | `/hotels/{hotel_id}/rooms/{room_id}` | Owning hotel owner | Delete room |
| GET | `/amenities` | Public | List amenities |
| POST | `/amenities` | Hotel owner | Create amenity |
| PUT | `/amenities/{amenity_id}` | Hotel owner | Update amenity |
| DELETE | `/amenities/{amenity_id}` | Hotel owner | Delete amenity |
| GET | `/hotels/{hotel_id}/amenities` | Public | List hotel amenities |
| PUT | `/hotels/{hotel_id}/amenities` | Owning hotel owner | Assign hotel amenities |
| GET | `/hotels/{hotel_id}/rooms/{room_id}/availability` | Public | Check room availability for dates and quantity |
| POST | `/hotels/{hotel_id}/documents` | Owning hotel owner | Upload PDF, DOCX, or TXT document (10 MiB default max) |
| GET | `/hotels/{hotel_id}/documents` | Owning hotel owner | List hotel document metadata |
| GET | `/hotels/{hotel_id}/documents/{document_id}/text` | Owning hotel owner | Retrieve extracted document text |
| POST | `/hotels/{hotel_id}/documents/{document_id}/index` | Owning hotel owner | Split, embed, and store an existing document's chunks in Qdrant |
| GET | `/hotels/{hotel_id}/bookings` | Owning hotel owner | List hotel's bookings |
| POST | `/bookings` | Customer | Create booking |
| GET | `/bookings` | Customer | List own bookings |
| GET | `/bookings/{booking_id}` | Owning customer | Booking details |
| POST | `/bookings/{booking_id}/cancel` | Owning customer | Cancel booking |
| GET | `/bookings/{booking_id}/refund` | Owning customer | Simulated refund status |

## Environment and run configuration

- Backend settings are loaded by Pydantic from `backend/.env`; see `backend/.env.example`.
- Local backend default: port `8000`; Angular dev proxy targets `http://127.0.0.1:8000`.
- Docker backend container: port `8000`, published on host port `8100`; frontend Nginx proxies `/api` to the backend service.
- Docker Compose provides SQLite and upload volumes and configures browser origins for CORS.
- `UPLOAD_DIR` selects local document storage (`uploads` locally, `/app/uploads` in Compose); `UPLOAD_MAX_BYTES` defaults to 10 MiB.
- Compose accepts `JWT_SECRET_KEY` from the process environment or a root `.env`; its example fallback and `backend/.env.example` value are development placeholders that must be replaced for deployment.
- Qdrant is available in Compose and the backend initializes its collection and stores hotel-document chunks there.

## Pending work

### Module 3.5 completion

- Add hotel profile edit UI; the backend update endpoint and frontend service method already exist.
- Add room edit UI; the backend update endpoint exists, but the dashboard service/UI currently only create and delete rooms.
- Add amenity assignment/management UI to the owner dashboard; backend amenity endpoints are available.
- Decide/implement owner cancellation-request handling if required; current dashboard only lists bookings and customer cancellation is direct.

### Remaining integration work

- Complete full-application frontend/backend end-to-end testing and Docker deployment integration (Module 6.4/6.5); the staff-chat UI has focused frontend and backend API tests.

### Not started

- Module 3.5 owner dashboard remains partial.
- Module 6: full-application end-to-end testing and deployment integration.

## Verification

Run from the project directory:

```bash
(cd backend && .venv/bin/pytest -q)
(cd frontend && npm test -- --watch=false)
(cd frontend && npm run build)
```

Latest verification: basic agent graph and chat API tests use a deterministic fake model; no live Gemini request is required by the test suite. See the backend test command above for current results.
