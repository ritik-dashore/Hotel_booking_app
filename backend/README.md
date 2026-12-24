# Hotel Booking API

FastAPI backend for the learning-focused hotel booking marketplace. It includes authentication, hotel/room/amenity management, search, availability, bookings, cancellation, and simulated refunds.

## Setup

From the repository root, start Qdrant first; the API initializes its collection during startup:

```bash
docker compose up -d qdrant
```

Then from `backend/`, create the local environment file, set a private `JWT_SECRET_KEY`, and add `GEMINI_API_KEY` if you want to use Gemini, RAG, or agent features. The key is not required for traditional hotel APIs.

```bash
cd backend
cp .env.example .env
python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --reload
```

For direct local development, open:

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/health

## Test

```bash
pytest -v
```

SQLite is configured with `DATABASE_URL=sqlite:///./hotel_booking.db` by default. The database file is created automatically when FastAPI starts. Never use the example JWT secret outside a disposable local environment.

## Database models

The initial application models are in `app/models`:

- `User` with customer/hotel-owner roles
- `Hotel` owned by a user
- `Room` belonging to a hotel
- `Amenity` with a many-to-many relationship to hotels

Run `pytest -v` to verify database connectivity and model relationships. Use FastAPI startup or `create_db_and_tables()` to create the tables.

## Authentication

- `POST /api/auth/register` creates a customer or hotel owner.
- `POST /api/auth/login` returns a bearer JWT.
- Protected routes use `get_current_user` from `app.api.routes.auth`.
- Role checks use `require_roles(UserRole.HOTEL_OWNER)` or the required role set.

Send tokens as `Authorization: Bearer <token>`.

Run `pytest -v` to verify registration, login, password rejection, and role authorization.

## Hotel CRUD

- `GET /api/hotels` lists hotels publicly.
- `GET /api/hotels/{hotel_id}` gets public hotel details.
- `GET /api/hotels/mine` lists hotels owned by the authenticated hotel owner.
- `POST /api/hotels` creates a hotel for the authenticated hotel owner.
- `PUT /api/hotels/{hotel_id}` updates only the authenticated owner's hotel.
- `DELETE /api/hotels/{hotel_id}` deletes only the authenticated owner's hotel.

Run `pytest tests/test_hotels.py -v` to verify CRUD and owner-level authorization.

## Hotel search

`GET /api/hotels` supports:

- `location` - partial, case-insensitive location match
- `min_price` - minimum room price
- `max_price` - maximum room price
- `min_capacity` - minimum guest capacity of a matching room
- `amenity_ids` - repeated amenity ID parameters; all selected amenities are required

Example:

```text
/api/hotels?location=goa&min_price=3000&max_price=6000&min_capacity=3&amenity_ids=1&amenity_ids=2
```

Run `pytest tests/test_hotel_search.py -v` to verify the filters.

## Room availability

`GET /api/hotels/{hotel_id}/rooms/{room_id}/availability` accepts:

- `check_in` - ISO date such as `2027-01-10`
- `check_out` - ISO date after `check_in`
- `rooms_requested` - number of rooms requested, default `1`

Confirmed bookings overlap when `existing.check_in < check_out` and `existing.check_out > check_in`. Cancelled bookings are excluded. Checkout and next check-in on the same date do not overlap.

Run `pytest tests/test_availability.py -v` to verify availability and overlap behavior.

## Booking APIs

- `POST /api/bookings` creates a booking for the authenticated customer.
- `GET /api/bookings` lists the authenticated customer's booking history.
- `GET /api/bookings/{booking_id}` gets details for the authenticated customer's booking.

Creation validates room availability and overlap before inserting the booking. The response includes simulated total price calculated as nightly price × nights × rooms requested.

Run `pytest tests/test_bookings.py -v` to verify booking creation, history, details, overlap rejection, and customer ownership.

## Booking cancellation and refunds

- `POST /api/bookings/{booking_id}/cancel` cancels a confirmed booking before check-in.
- `GET /api/bookings/{booking_id}/refund` returns the simulated refund status and amount.

The learning refund policy is:

- 7 or more days before check-in: 100% refund
- 2-6 days before check-in: 50% refund
- Less than 2 days before check-in or at/after check-in: no refund

Refunds are simulated and marked completed immediately. Run `pytest tests/test_bookings.py -v` for cancellation and refund verification.

## Rooms and amenities

- `GET/POST /api/hotels/{hotel_id}/rooms`
- `PUT/DELETE /api/hotels/{hotel_id}/rooms/{room_id}`
- `GET/POST /api/amenities`
- `PUT/DELETE /api/amenities/{amenity_id}`
- `GET/PUT /api/hotels/{hotel_id}/amenities`
- `POST /api/hotels/{hotel_id}/documents` uploads an owner-only PDF, DOCX, or TXT file and extracts its text.
- `GET /api/hotels/{hotel_id}/documents` lists uploaded document metadata for the owning hotel owner.
- `GET /api/hotels/{hotel_id}/documents/{document_id}/text` returns extracted text to the owning hotel owner.
- `POST /api/hotels/{hotel_id}/documents/{document_id}/index` reindexes an existing document for the owning hotel owner.

Room and amenity mutations require a hotel-owner JWT. Amenity assignment is limited to the authenticated hotel's owner.

Run `pytest tests/test_rooms_amenities.py -v` to verify room CRUD, amenity CRUD, assignments, and authorization.

## Hotel documents

- `POST /api/hotels/{hotel_id}/documents` uploads a PDF, DOCX, or TXT file for a hotel owned by the authenticated hotel owner.
- `GET /api/hotels/{hotel_id}/documents` lists that hotel's uploaded document metadata.

Files use generated storage names under `UPLOAD_DIR` (default: `uploads`, relative to the backend working directory). Metadata is stored in SQLite for later RAG processing. The default upload size limit is 10 MiB and can be changed with `UPLOAD_MAX_BYTES`. Docker Compose stores files under `/app/uploads`, backed by the persistent `upload_data` volume.

```bash
curl -X POST http://localhost:8000/api/hotels/1/documents \
  -H "Authorization: Bearer <owner-jwt>" \
  -F "file=@cancellation-policy.pdf"
curl http://localhost:8000/api/hotels/1/documents \
  -H "Authorization: Bearer <owner-jwt>"
```

## Hotel documents

Hotel owners can upload PDF, DOCX, and TXT documents for hotels they own. PDF text is extracted page-by-page with `pypdf`; DOCX paragraphs and tables are extracted with `python-docx`; TXT files are decoded as UTF-8 (including a UTF-8 BOM). Extracted text is normalized and saved in SQLite during upload, then split, embedded with Gemini, and stored as Qdrant points. Invalid, encrypted, or textless documents are rejected with HTTP 422. If Gemini or Qdrant is unavailable, the upload returns HTTP 503 and does not leave a document record or uploaded file.

Files are stored under `UPLOAD_DIR` (default: `backend/uploads`) with generated storage names; original filenames, file metadata, and extracted text are recorded in SQLite for later RAG processing. The default upload size limit is 10 MiB and can be changed with `UPLOAD_MAX_BYTES`. Docker Compose stores files in `/app/uploads`, backed by the persistent `upload_data` volume. Existing document tables are migrated at startup to add the nullable `extracted_text` column. When an older document record has no extracted text, requesting its text triggers extraction from the stored file.

## Document text cleaning and splitting

`app.services.document_text_processing` provides reusable `clean_text()` and `split_text()` helpers for RAG preparation. Cleaning removes control characters, normalizes horizontal whitespace, and preserves paragraph boundaries. Splitting uses LangChain's `RecursiveCharacterTextSplitter` with paragraph, line, word, and character separators; defaults are 1,000 characters per chunk and 200 characters of overlap. `split_text()` cleans input first and returns an empty list for empty text. Chunk size must be positive, and overlap must be non-negative and smaller than chunk size.

This helper prepares extracted text for vector indexing. Verify it with:

```bash
pytest tests/test_document_text_processing.py -v
```

## Gemini embeddings

The backend service `app.services.gemini_embeddings.generate_embeddings()` accepts a sequence of text chunks and returns one float vector per input, in the same order. It uses `gemini-embedding-001`, `RETRIEVAL_DOCUMENT` task type, and 768 output dimensions by default. For customer question vectors, pass `task_type="RETRIEVAL_QUERY"`. Requests are sent in batches of 32 by default; batch size can be changed per call.

Set `GEMINI_API_KEY` in `backend/.env` for local development. For Docker Compose, set it in the root `.env`; Compose forwards the key to the backend without putting it into the image. `GEMINI_EMBEDDING_MODEL` and `GEMINI_EMBEDDING_DIMENSIONS` optionally configure the embedding model and vector size. `GEMINI_GENERATION_MODEL` configures the answer-generation model (default: `gemini-2.5-flash`). Keep the key private and do not commit it.

Example from `backend/`:

```bash
.venv/bin/python -c 'from app.services.gemini_embeddings import generate_embeddings; vectors = generate_embeddings(["Hotel check-in starts at 3 PM."]); print(len(vectors), len(vectors[0]))'
```

Calling this example contacts Google's Gemini API and may incur API usage. Unit tests mock the SDK and do not make network calls. Vectors are used by the document-indexing pipeline and stored in Qdrant with each source text chunk.

## LangGraph conversational agent

The agent lives in `app/ai/agent/`. It uses a typed `AgentState` containing the conversation messages, a Gemini chat model, and a LangGraph `StateGraph` with an assistant node. Its tools reuse backend services to search hotels, search individual rooms, check date-specific room availability, retrieve hotel-specific policy passages with RAG, create customer bookings, retrieve customer booking details, cancel customer bookings, check refund status, and request a hotel-staff handoff. Room search supports location, nightly price, guest capacity, room category, and hotel amenity ID filters; results include hotel and room IDs for availability lookup. Availability checks need those IDs, check-in/check-out dates, and an optional number of rooms. RAG retrieval filters sources to one hotel ID and the agent must base hotel policy answers only on returned passages, stating when no relevant source is found. Booking creation requires customer login and a separate explicit confirmation of a matching quote. Cancellation is previewed with its refund amount before a separate explicit confirmation; booking-management tools are customer-scoped.

Conversation messages are checkpointed in the same SQLite database configured by `DATABASE_URL`. The `conversation_id` returned from the first request identifies the thread and lets the graph reload its message state on future requests. Keep this ID private; anyone who has it can access that conversation because these starter conversation endpoints do not yet require authentication.

Set `GEMINI_API_KEY` and optionally `GEMINI_CHAT_MODEL` (default: `gemini-2.5-flash`). Start a conversation by sending a message to `POST /api/agent/chat`:

```bash
curl -X POST http://localhost:8000/api/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"Hello, what can you help me with?"}'
```

The response contains a `conversation_id` and `reply`. Continue the same thread by including that ID and only the new message—do not resend its previous history:

```bash
curl -X POST http://localhost:8000/api/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"conversation_id":"<id-from-response>","message":"Can you explain more?"}'

curl http://localhost:8000/api/agent/conversations/<id-from-response>
curl -X DELETE http://localhost:8000/api/agent/conversations/<id-from-response>
```

The history endpoint returns saved user/assistant messages. The delete endpoint permanently removes the thread’s checkpoint data. For compatibility, a new thread can optionally be seeded with at most 20 history turns; each message is limited to 4,000 characters. The test suite verifies that a thread remains available after its SQLite connection is reopened:

```bash
.venv/bin/pytest tests/test_agent.py -v
```

Agent setup/configuration errors and unexpected model/graph failures return HTTP 503 with a customer-safe message. Unexpected invocation and conversation checkpoint failures are logged on the backend; tool execution errors are logged and passed to the assistant as a sanitized failure that explicitly forbids claiming success. Provider-specific exception details are not returned in the API response or exposed to the assistant. Invalid requests still return FastAPI validation errors (HTTP 422), and missing conversation history returns HTTP 404.

For example, send `"Find rooms in Goa for at least 3 guests under 5000 per night"` as the message. Gemini can call `search_rooms`; results include `hotel_id` and `room_id`. For a date-specific request, the agent can then call `check_room_availability` using those IDs and the requested dates. The availability tool uses the existing availability service, including overlapping confirmed bookings, and reports the available quantity. It does not create a booking or reserve inventory. `search_hotels` returns at most 10 hotels and `search_rooms` returns at most 20 rooms. Amenity filters use amenity IDs, not names.

To use booking-management tools through the agent, send a valid customer JWT in the `Authorization: Bearer <token>` header to `POST /api/agent/chat`. In Swagger's **Authorize** dialog, paste only the `access_token` value from `/api/auth/login` (do not add the `Bearer ` prefix; Swagger adds it). The token must belong to a user whose role is `customer`; a hotel-owner token is valid authentication but cannot access customer bookings. Regular chat remains available without authentication. Start a new conversation without a `conversation_id` first; the API returns a new ID. Do not reuse the Swagger example ID `3fa85f64-5717-4562-b3fc-2c963f66afa6` or an old unauthenticated conversation when testing booking, because checkpointed messages remain in that thread. To create a booking, the agent first creates a quote and asks the customer to confirm its hotel, room, dates, number of rooms, and total price. The backend uses that saved quote as authoritative rather than trusting regenerated model arguments, requires explicit confirmation in the next customer message, and rechecks current availability and price before creation. To cancel, ask for cancellation using the booking ID. The agent shows the booking and estimated refund first, then cancels only after a separate explicit confirmation of that preview. To check a refund, ask for refund status and provide the booking ID if needed; the tool reports booking status, refund status, amount, and cancellation date for the authenticated customer's own booking only. The tools use existing booking services and do not accept a customer ID from the model.

### Hotel staff handoff

The staff handoff tool is available to authenticated customers. Ask the agent to connect you with staff and specify the hotel if it is not already clear. The agent creates or reuses an open conversation for that customer and hotel, saves a handoff context message containing the reason and recent conversation excerpts, and returns a staff conversation ID. A staff account must belong to the hotel owner to list or reply to that conversation. Customers and owners use these protected endpoints with their JWT:

```text
GET  /api/staff-chat/conversations
POST /api/staff-chat/conversations
GET  /api/staff-chat/conversations/{conversation_id}/messages
POST /api/staff-chat/conversations/{conversation_id}/messages
POST /api/staff-chat/conversations/{conversation_id}/close
```

Customers start a conversation from the hotel details page's **Chat with hotel staff** link; the initial POST includes `hotel_id` and the customer's first message, for example `{"hotel_id":1,"content":"I will arrive at 4 PM."}`. It creates or reuses the customer's open thread for that hotel and returns the numeric staff-chat conversation `id`. The customer and hotel owner can exchange messages with the messages endpoints until either side closes the conversation; closed threads are read-only. Angular provides a staff-chat inbox at `/staff-chat` and polls an open thread for replies. The flow does not send push/email notifications.

After updating code while running with Docker Compose, rebuild and restart the backend (`docker compose up --build -d backend`) before testing in Swagger. The backend container does not mount source code for live reload.

In this graph, **State** is the shared conversation data (`messages`); **Nodes** are functions that process state (the assistant calls Gemini and the tool node runs hotel, room, availability, RAG retrieval, booking, booking-detail, cancellation, refund-status, or staff-handoff tools); **Edges** determine what runs next; and **StateGraph** connects the state schema, nodes, and edges into an executable workflow. If Gemini asks to use a tool, the conditional edge routes to the tool node and then back to the assistant; otherwise the graph ends after its reply.

Run the focused tool and graph tests with:

```bash
.venv/bin/pytest tests/test_agent_hotel_search.py tests/test_agent_room_tools.py tests/test_agent_rag.py tests/test_agent_booking.py tests/test_agent_booking_management.py tests/test_agent.py tests/test_agent_e2e.py tests/test_staff_chat.py tests/test_bookings.py -v
```

`test_agent_e2e.py` sends authenticated HTTP requests through the actual FastAPI agent route and LangGraph, using an isolated SQLite database, an in-memory checkpointer, and a deterministic fake model. It verifies room search, date availability, the booking quote gate, and creation only after customer confirmation. The test does not call Gemini or Qdrant. This is backend agent-flow integration coverage; it is separate from the full frontend/deployment end-to-end testing in Module 6.

## Qdrant collection

The backend uses `qdrant-client` to create the configured collection automatically during FastAPI startup. The default collection is `hotel_documents`, configured with cosine distance and the same vector size as `GEMINI_EMBEDDING_DIMENSIONS` (768 by default). Startup validates an existing collection and fails with a configuration error if its vector size or distance does not match; it does not delete or recreate existing collections.

For local development, start Qdrant before starting FastAPI:

```bash
docker compose up -d qdrant
```

Configure `QDRANT_URL` (default `http://localhost:6333`) and `QDRANT_COLLECTION_NAME` in `backend/.env` as needed. In Docker Compose the backend connects to `http://qdrant:6333` and waits for Qdrant's health check before starting. Qdrant data persists in the `qdrant_data` volume. The collection stores one point per text chunk. Each point includes `hotel_id`, `document_id`, `chunk_index`, and the chunk `text` in its payload. Point IDs are deterministic for each hotel/document/chunk index, so reindexing replaces the same document's points instead of duplicating them.

Customers can search the indexed documents for one hotel using `POST /api/hotels/{hotel_id}/documents/search`. The backend embeds the question as a `RETRIEVAL_QUERY` and filters Qdrant results by `hotel_id`; it returns up to five chunks by default (maximum 20), including each chunk's document ID, index, text, and similarity score. The endpoint is public so customers can ask about policies without an owner login. A valid `GEMINI_API_KEY` and running Qdrant service are required.

```bash
curl -X POST http://localhost:8000/api/hotels/1/documents/search \
  -H "Content-Type: application/json" \
  -d '{"query":"What is the cancellation policy?","limit":5}'
```

For a generated, policy-grounded answer, use `POST /api/hotels/{hotel_id}/documents/answer` with the same JSON body. The backend retrieves hotel-specific chunks, includes them with their document/chunk identifiers in a structured prompt, and asks Gemini to answer only from those excerpts. The response includes both `answer` and `sources`. If no chunks match, it returns a fixed “not found in uploaded policies” answer without asking Gemini to generate one.

```bash
curl -X POST http://localhost:8000/api/hotels/1/documents/answer \
  -H "Content-Type: application/json" \
  -d '{"query":"What is the cancellation policy?","limit":5}'
```

Gemini generation requires `GEMINI_API_KEY`; generation failures return HTTP 503. The prompt instructs the model not to invent policy details, to treat question and excerpts as data rather than instructions, and to disclose missing or conflicting information. The API workflow test exercises query embedding, hotel-filtered retrieval from in-memory Qdrant, prompt construction, answer generation, and source serialization with Gemini calls mocked (no network access):

```bash
.venv/bin/pytest tests/test_hotel_documents.py::test_rag_answer_api_runs_complete_retrieval_workflow -v
```

The collection can be checked in Qdrant's dashboard at `http://localhost:6333/dashboard` or through `GET http://localhost:6333/collections`.

Documents uploaded before Qdrant indexing was added can be indexed with the owner-only endpoint `POST /api/hotels/{hotel_id}/documents/{document_id}/index`. It returns the number of indexed chunks. Reindexing requires a configured Gemini API key and a running Qdrant service.

```bash
curl -X POST http://localhost:8000/api/hotels/1/documents \
  -H "Authorization: Bearer <owner-jwt>" \
  -F "file=@cancellation-policy.pdf"
curl http://localhost:8000/api/hotels/1/documents \
  -H "Authorization: Bearer <owner-jwt>"
```
