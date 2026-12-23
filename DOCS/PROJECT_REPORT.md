# Project Report: Museum Ticketing & AI Cultural Guide

**Project:** Museum Ticketing & AI Cultural Guide  
**Author:** Alessio Manera  
**Group:** Group-11 (single-person group)  
**Course:** Lab of Web Technologies (AY 2025/26), Ca' Foscari University of Venice  
**Submission date:** September 4, 2026  
**Repository:** `https://github.com/alessiomanera/web-tech-lab-2026`

---

## 1. Description and Goals

### The problem

Booking a cultural visit in Italy is fragmented and high-friction. Ticketing is spread across dozens of venue-specific portals with inconsistent flows. Deciding *what* to see is left entirely to the visitor and a pile of browser tabs, which is hardest exactly when it matters: a limited time budget, a mixed-age group, or a specific interest such as Renaissance painting or Ancient Rome. No single place both sells the ticket and helps plan the visit.

### The solution

I built a full-stack web application that does both. It presents a curated catalog of 12 bookable cultural experiences across six Italian cities (Florence, Rome, Venice, Milan, Turin, Naples), backed by 12 museums and cultural sites, one per experience. Alongside the catalog sits a conversational AI concierge that recommends experiences drawn from that same catalog and can place a ready-to-book card directly into the chat. Recommendations are grounded in the application's own relational database, and the server verifies each bookable card against the catalog.

### The four modules

1. **User authentication and cultural profiling.** Registration and login use Flask's signed client-side session cookies and Werkzeug's default scrypt password hashing. An account dashboard lists digital passes and past visits, and a persisted Markdown "Cultural Taste Profile" is updated by the concierge as the conversation reveals preferences.
2. **Experience and museum catalog directory.** A dynamic catalog with city pills and keyword search across titles, cities, descriptions, themes, highlights, and linked museum names. The theme filter is available only through the `?theme=` URL parameter. Search and city links preserve it, and Reset clears it. Per-experience detail pages cover duration, pricing, inclusions, and highlights.
3. **Four-step ticketing and reservation engine.** The booking wizard lets the user choose a package, pick add-ons, and select an available slot within 90 calendar days. Validation errors preserve the submitted choices. The review and pass show the Booking Total. The app does not collect payment. A successful POST redirects to an owner-only GET at `/booking/<booking_code>`, which shows the digital pass. The profile links each booking code to its pass. Once the visit starts, the owner can leave a 1 to 5 star rating and a written review.
4. **Grounded AI cultural concierge.** This is the core feature. Conversational discovery runs on the Google Gemini API using Retrieval-Augmented Generation (RAG): the live `experiences` catalog is injected into the model's system instruction to guide recommendations. The model emits an in-band `[RECOMMEND: id=…, title=…, city=…, price=…]` protocol tag. The server discards tags with unknown or missing IDs and fills in the title, city, and price from the matching catalog entry before the front end renders the card. The concierge writes back a structured Markdown taste profile that persists across sessions.

   This path needs a Gemini API key. Without one, or if an API call fails mid-session, the concierge falls back to a limited keyword-matching mode: it matches the message against catalog cities and themes and returns a single templated recommendation card. The fallback performs no RAG grounding, no multi-factor reasoning, and no taste-profile extraction. It exists as a network and quota safety net so the rest of the application stays navigable during evaluation; it is not an equivalent of the real concierge.

---

## 2. How to Run the Application

### Prerequisites

- Python 3.11 or newer
- Git, only needed if cloning. If the project is already available as an extracted directory (for example, unzipped from a Moodle submission), Git is not required and setup starts directly at "Create and activate a virtual environment" below.
- An internet connection, to install dependencies and optionally to reach the Gemini API.

### Setup

```bash
git clone https://github.com/alessiomanera/web-tech-lab-2026.git
cd web-tech-lab-2026

# Create and activate a virtual environment
python3 -m venv venv         # macOS / Linux
# Windows: python -m venv venv
# Windows (PowerShell):   .\venv\Scripts\Activate.ps1
#   -> if PowerShell refuses with "running scripts is disabled on this system",
#      run this first, then retry the line above:
#      Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
# Windows (cmd):          .\venv\Scripts\activate.bat
# macOS / Linux:          source venv/bin/activate
# The terminal prompt will display the "(venv)" prefix, confirming activation.

pip install -r requirements.txt   # installs Flask 3.1.3, python-dotenv 1.2.4, google-genai 3.12.0

# Copy the environment template
cp .env.example .env        # Windows: copy .env.example .env

python seed.py               # create and populate the database; look for
                              # "Database successfully seeded..." to confirm it worked
python app.py                 # start the development server; look for
                               # "Running on http://127.0.0.1:5000"
```

Then open `http://127.0.0.1:5000/` in a browser. If port 5000 is already in use ("Address already in use", common on macOS where AirPlay Receiver defaults to port 5000), port 5000 can be freed or the application can be started on an alternate port with `python -c "from app import create_app; create_app().run(port=5001)"`, then open `http://127.0.0.1:5001/` instead.

### The two `.env` settings

`.env` (copied from `.env.example` above) holds two settings. Both are worth understanding before assuming something is broken:

- **`FLASK_SECRET_KEY`** signs login session cookies. If missing, empty, or still the placeholder, the app generates a key for the current process. Logins end on restart unless a persistent key is configured. Setup works with the template values.
- **`GEMINI_API_KEY`** is recommended for full evaluation, as described below. Leaving the placeholder in place activates the labelled offline fallback mode.

### Gemini API key, recommended for full evaluation

The AI Cultural Concierge (module 4) is the core feature of the project, and it runs on the Google Gemini API. To evaluate it properly, set a key:

1. Go to [Google AI Studio](https://aistudio.google.com/app/apikey) and sign in with any Google account.
2. Click **Create API key**.
3. Copy the key and paste it into `.env` as `GEMINI_API_KEY=`, replacing `your_gemini_api_key_here`. This takes about two minutes and needs no credit card.

The model defaults to `gemini-flash-lite-latest` and can be overridden with `GEMINI_MODEL`. With a key, the concierge uses `google-genai` to perform RAG grounding on the live catalog and extract a persistent taste profile from the conversation. Each Gemini request has a 30-second timeout.

Without a key the app still starts and every other module works, but the concierge drops to a labelled offline demo mode: a deterministic keyword matcher that returns one templated recommendation card, with no RAG grounding and no taste-profile updates. The concierge view shows a banner while this mode is active. The fallback is a resilience feature covering network and quota failures, not a substitute for the real concierge.

### Demo account

`seed.py` creates a ready-to-use account with a pre-populated Cultural Taste Profile for the concierge and dashboard on first login. The demo account starts with no bookings. Create a booking to demonstrate the digital pass.

| Email | Password |
| :--- | :--- |
| `alessio@example.com` | `password123` |

A fresh account can also be registered directly at `/register`.

> **Warning:** `seed.py` drops and recreates every table. Any accounts or bookings created since the last seed are permanently deleted. Run it once on first setup, or whenever a clean demo state is wanted.

---

## 3. Contributions and Roles

Group-11 is a single-person group, so every decision behind this project is mine: the competitor research, the architecture and technology choices (including moving off Flask-SQLAlchemy to raw `sqlite3`), the Neubrutalism design system, the test suite, and the documentation. No other people were involved.

For clarity, here is how the work breaks down by workstream, all of it carried out by me:

| Workstream | Concrete artifacts produced |
| :--- | :--- |
| **Database and schema design** | `schema.sql` (relational DDL for `users`, `museums`, `exhibitions`, `experiences`, `tickets`, with `ON DELETE CASCADE` on tickets and `ON DELETE SET NULL` on `experiences.museum_id`); `database.py` (per-request `sqlite3` connection context manager with `PRAGMA foreign_keys = ON`); `seed.py` (12 museums, 12 curated experiences across 6 cities, demo account). |
| **Backend and REST API** | `app.py` (application factory, 400/404/500 handlers); `routes.py` (16 routes, including `/booking/<booking_code>` and the four JSON endpoints `/api/book`, `/api/chat`, `/api/feedback`, `/api/profile/reset-memory`); `auth.py` (3 routes for registration, login, and logout, plus `@login_required` and safe `next` redirect handling). Parameterized SQL throughout. |
| **AI and RAG integration** | `_call_gemini_concierge()` in `routes.py`: RAG prompt construction grounded on the live catalog, verification of `[RECOMMEND: …]` tags against catalog IDs, Markdown taste-profile extraction and persistence, and the local heuristic fallback matcher. |
| **Frontend and design system** | 13 Jinja2 templates (12 child templates extending the master `base.html` layout); the vanilla Neubrutalist CSS system (`variables.css`, `layout.css`, `components.css`, `utilities.css`); five vanilla JavaScript files (`api.js`, `ui.js`, `bookingWizard.js`, `concierge.js`, `profile.js`) loaded with `defer` in dependency order from the base and page templates. The classic scripts share a global scope and require no bundler or build step. The base template also provides the anti-FOUC theme bootstrap and the light/dark toggle. |
| **QA and test suite** | `tests/`: 94 `unittest` integration tests against isolated temporary SQLite databases, covering database constraints, authentication, catalog filtering, booking arithmetic, concierge RAG and fallback, the feedback loop and its validation, and the custom error pages. |
| **Documentation** | `README.md`, `DOCS/1-Page_Project_Proposal.md`, `DOCS/Competitor_Analysis.md`, `ROADMAP.md`, `LICENSE`, and this report. |

As a solo developer, I made every workstream and architectural choice individually traceable: each area above maps to concrete source files, and an incremental git history of over 75 commits documents the implementation step by step.

---

## 4. Architecture Overview

The application uses the Flask application-factory pattern. `create_app(test_config=None)` builds and configures the app, and passing a `test_config` lets the test suite point each test at its own throwaway SQLite file, so tests never touch a shared database.

Request lifecycle:

```
Browser
  │  HTTP request
  ▼
Flask routing  ->  Blueprint view  (main_bp in routes.py  /  auth_bp in auth.py)
  │
  ▼
get_db()  ->  per-request sqlite3 connection  (PRAGMA foreign_keys = ON, Row factory)
  │
  ▼
Parameterized SQL  ( ? placeholders only, no string interpolation anywhere )
  │
  ├─>  Jinja2 template render  ->  HTML response   (page routes)
  └─>  jsonify(...)             ->  JSON response   (/api/* routes consumed by fetch)
```

- **No Object-Relational Mapping (ORM).** All persistence is raw `sqlite3` with parameterized queries. I chose this to keep the data layer transparent and auditable, and because it matches the database pattern demonstrated in the course's own `week_5_database_exercise`: raw `sqlite3`, `Row` factory, hand-written SQL, and Werkzeug hashing.
- **Blueprints** separate authentication (`auth_bp`) from the core application (`main_bp`).
- **Sessions** use Flask's signed cookies, and `@login_required` gates the booking wizard, digital pass, concierge, profile, and JSON endpoints. It clears stale sessions and returns HTTP 401 with a JSON error on API requests that reach it without a valid login.
- **Error handling** is centralised: `abort(404)` and unhandled errors render branded `400.html`, `404.html`, and `500.html` pages.

---

## 5. Testing

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

**94 tests, all passing.** They run at integration level, using the real Flask test client against a real SQLite database, isolated in a temporary file that is created and destroyed per test.

| Module | Tests | What it proves |
| :--- | ---: | :--- |
| `test_database.py` | 5 | `PRAGMA foreign_keys = ON` is active per connection; `UNIQUE` constraints hold on email and booking code; `ON DELETE CASCADE` and `SET NULL` behave as declared. |
| `test_auth.py` | 30 | Case-insensitive registration and login, including legacy mixed-case emails. Stale sessions are cleared and protected APIs return a JSON 401. Registration stores a value that differs from the plaintext password and verifies with Werkzeug's `check_password_hash`. Tests cover login success and failure, POST-only logout, `@login_required` redirects, preservation of safe `?next=` targets, rejection of unsafe targets, and secret-key fallback and overrides. CSRF tests cover HTML and JSON POSTs with missing, forged, and valid tokens, plus unaffected GET requests. |
| `test_catalog.py` | 12 | City, theme, and keyword filtering produce the correct subset. Seeded search covers themes, highlights, and linked museums. Search and city links preserve the theme parameter, and Reset clears it. Detail pages render, and missing or out-of-range experience IDs return the branded custom 404 page. |
| `test_booking.py` | 19 | Four-step wizard rendering, owner-only pass redirects without duplicate bookings on refresh, HTTP 400 with choices preserved for invalid booking forms, and retries limited to booking-code collisions. Tests cover the inclusive 90-day visit-date window, elapsed slots today, integer or digit-string experience IDs, whole guest counts from 1 to 6, and prices calculated from catalog add-ons. Unhashable add-on IDs are ignored. |
| `test_concierge.py` | 14 | Grounded Gemini RAG (mocked) verifies `[RECOMMEND: …]` tags and persists the extracted taste profile. Tests cover a profile reset during an in-flight reply, the prompt, request timeout, model fallback, malformed and non-object JSON, message type and length, and the card title's bold class. The offline heuristic fallback matches by city and theme. Empty messages are rejected, and markup in a stored taste profile is escaped. |
| `test_feedback.py` | 9 | Ratings persist for the owning user once the visit starts. The API returns 404 for another user's ticket and 400 for invalid field types, out-of-range ratings, or reviews submitted too early. The profile only shows the review form after the slot starts. |
| `test_errors.py` | 5 | Custom `400.html`, `404.html`, and `500.html` pages render with the correct status codes, and the profile dashboard renders. |

---

## 6. Security Measures

| Measure | Implementation |
| :--- | :--- |
| **SQL injection** | Parameterized queries throughout, using `?` placeholders, verified across every statement in `routes.py`, `auth.py`, `database.py`, and `seed.py`. There is no f-string or `%`-formatted SQL anywhere. |
| **Password storage** | Werkzeug `generate_password_hash` uses its default scrypt method with a per-user salt. `check_password_hash` verifies the submitted password. Plaintext passwords are never stored or logged. |
| **Authentication and authorisation** | Flask signed-cookie sessions; `@login_required` on the booking wizard, digital pass, concierge, profile, and JSON endpoints. Pass reads and feedback writes verify `user_id` ownership of the target booking. |
| **Server-side output escaping** | Jinja2 autoescaping on all templates. The one former `safe` filter on user-controlled taste-profile text was removed and replaced with plain interpolation plus a CSS `white-space: pre-line` class. |
| **Client-side output escaping** | `concierge.js` escapes every HTML-significant character in user chat input, model output, and the stored taste profile before it reaches the DOM, via `escapeHtml`, with each taste profile value and label escaped before the resulting markup is inserted through `innerHTML`. `bookingWizard.js` sets add-on names through `textContent`. This closes a reflected and stored XSS vector in the chat renderer. |
| **Cross-site request forgery (CSRF)** | Every state-changing request must present a per-session token minted with `secrets.token_urlsafe(32)` and compared with `secrets.compare_digest`. It reaches the server as a hidden `csrf_token` field on the HTML forms and an `X-CSRFToken` header on the JSON endpoints, enforced centrally by a `before_request` hook rather than per route. I implemented it directly rather than pulling in Flask-WTF, so the mechanism stays visible in the codebase. As a second layer, the session cookie is set `HttpOnly` and `SameSite=Lax` explicitly, so the browser will not attach it to a cross-site POST in the first place. Logout is a POST for the same reason: a GET logout can be triggered by anything that loads a URL, including an `<img>` tag on a third-party page. |
| **Open-redirect protection** | The post-login `?next=` target must be a same-site relative path without backslashes or control characters. Absolute URLs and protocol-relative `//` targets send the user to the home page after login. A valid target retains the original GET query string and survives a failed login attempt. |
| **Server-side pricing integrity** | A booking request may only name *which* add-ons it wants. `create_booking()` re-reads each add-on's name and price from the chosen experience's own catalog entry, drops unknown ids, and collapses duplicates, so a crafted payload cannot invent an add-on or discount the total. Regression tests cover catalog pricing, unknown IDs, and unhashable IDs. |
| **Booking-code collisions** | Booking codes are `EXP-2026-` plus six random alphanumerics on a `UNIQUE` column. Insertion retries only when that booking code already exists. |

---

## 7. Known Limitations

These are the honest scope boundaries of what I delivered:

- **Session-scoped CSRF tokens.** The token lives in the signed session cookie and lasts as long as the session, rather than rotating per form. That is the standard trade-off for a server-rendered app of this size; per-request rotation would break the back button and concurrent tabs without meaningfully raising the bar here.
- **The concierge is single-turn.** No running conversation history is sent to Gemini. Continuity between messages is carried only by the persisted Cultural Taste Profile.
- **RAG grounding covers the `experiences` table only**, meaning the 12 bookable packages. It does not ground on `museums` or `exhibitions`, and it does not know venue logistics such as street addresses, general opening hours, or physical accessibility.
- **`exhibitions` is schema-only.** The table exists in `schema.sql`, is populated by `seed.py`, and enforces a foreign key to `museums`, but no route or template currently reads from it.
- **No payment integration.** Booking issues a digital pass and a booking code; no money changes hands.
- **No capacity or inventory model.** Time slots never sell out, and there is no per-slot seat count. The server and date picker enforce the window from today through 90 days ahead. The server also rejects a slot that has already started, using its local clock.
- **Not a production deployment.** SQLite and the Flask development server are appropriate for this assignment and for local evaluation, not for production traffic.
- **Responsive coverage** is verified at 320, 375, 768, and 1440 px across every page, with no horizontal overflow at any width. The layout is nonetheless designed desktop-first: a phone gets a correct stacked layout rather than a purpose-built mobile experience.
