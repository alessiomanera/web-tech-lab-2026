# Museum Ticketing & AI Cultural Guide

**Author:** Alessio Manera  
**Course:** Lab of Web Technologies (AY 2025/26)  
**Group:** Group-11 (single-person group)

A full-stack web application for discovering and booking tickets to museums and cultural sites in Italy, paired with an AI cultural concierge. The concierge runs on Google Gemini using Retrieval-Augmented Generation over the application's own SQLite catalog, and the server verifies every recommendation card against that catalog.

> **Full documentation is in [`DOCS/PROJECT_REPORT.md`](DOCS/PROJECT_REPORT.md)** (also provided as a PDF). It covers the goals, architecture, contributions, testing, security measures, and known limitations. This README is the short version: what it is, and how to run it.

---

## Screenshots

![AI concierge chat: a Gemini reply recommends Michelangelo's David in Florence with a bookable 22 euro card, next to the visitor's taste profile](DOCS/screenshots/ai-concierge.png)

*AI concierge: a Gemini reply with a bookable card from the catalog, beside the saved taste profile.*

| | |
| :---: | :---: |
| ![Home page with the headline Culture, Unlocked and Tailored to You and buttons for the catalog and the concierge](DOCS/screenshots/home.png)<br>Home page | ![Catalog cards for experiences in Florence, Rome and Venice with photos, prices and durations](DOCS/screenshots/experiences-catalogue.webp)<br>Catalog of 12 experiences in six cities |
| ![Detail page of the Florence Renaissance experience with a photo, theme, duration and description](DOCS/screenshots/experience-detail.webp)<br>Experience detail page | ![Booking wizard at step 3 of 4, showing date, time slot, two guests, two add-ons and a 98 euro total](DOCS/screenshots/booking-wizard.png)<br>Booking wizard, step 3 of 4 |
| ![Profile page with a confirmed digital pass and booking code beside the taste profile](DOCS/screenshots/profile.png)<br>Digital pass and taste profile | ![Home page highlights in dark mode, with three experience cards](DOCS/screenshots/dark-mode.webp)<br>Dark mode |

<p align="center"><img src="DOCS/screenshots/mobile-catalogue.webp" width="260" alt="Catalog card on a 390 pixel wide phone screen, with price and booking buttons"><br>Catalog on mobile</p>

---

## Stack

| Layer | Choice |
| :--- | :--- |
| Frontend | Semantic HTML5 with Jinja2 template inheritance; vanilla CSS3 (custom Neubrutalist design system, no framework); vanilla JavaScript, ES6+ syntax, loaded as classic deferred scripts with no bundler |
| Backend | Python 3.11 or newer and Flask 3.1.3, application-factory pattern, two Blueprints (`routes.py`, `auth.py`) |
| Database | Raw SQLite3 with parameterized queries via the standard library `sqlite3`. No ORM. Tables: `users`, `museums`, `exhibitions`, `experiences`, `tickets` |
| AI | Google Gemini (`gemini-flash-lite-latest`, set via `GEMINI_MODEL`) through the `google-genai` 3.12.0 SDK, with RAG grounding on the live `experiences` catalog |
| Tests | 94 integration tests using the standard library `unittest` |

---

## Quick start

Requires Python 3.11 or newer. If you already have the project folder, start at step 2 from inside it. Git is only needed to clone the project.

```bash
# 1. Get the code
git clone https://github.com/alessiomanera/web-tech-lab-2026.git
cd web-tech-lab-2026

# 2. Create and activate a virtual environment
python3 -m venv venv         # macOS / Linux
# Windows: python -m venv venv
#    Windows (PowerShell):  .\venv\Scripts\Activate.ps1
#    Windows (cmd):         .\venv\Scripts\activate.bat
#    macOS / Linux:         source venv/bin/activate
#    Your prompt should now start with "(venv)".

# 3. Install dependencies (Flask 3.1.3, python-dotenv 1.2.4, google-genai 3.12.0)
pip install -r requirements.txt

# 4. Create your .env from the template
cp .env.example .env        # Windows: copy .env.example .env

# 5. Create and populate the database (run once)
python seed.py

# 6. Run
python app.py               # then open http://127.0.0.1:5000/
```

**Demo account:** `alessio@example.com` / `password123`

Search matches experience titles, cities, descriptions, themes, highlights, and linked museum names. An optional `?theme=` URL filter stays in effect during search and city changes until Reset. The wizard selects the first available slot by default, uses a 90-calendar-day window, and preserves the user's choices after validation errors. The review and digital pass show the Booking Total. The app does not collect payment. A successful submission redirects to the owner's digital pass, which is also linked from the profile. Reviews open when the visit starts.

> `seed.py` drops and recreates every table. Anything created since the last seed is permanently deleted.

### Two things that commonly trip up a first run

- **PowerShell says "running scripts is disabled on this system".** Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` once in that same terminal, then retry the activate line. It only affects that one window.
- **"Address already in use" on port 5000.** Common on macOS, where AirPlay Receiver claims it. Either free the port, or run on another one: `python -c "from app import create_app; create_app().run(port=5001)"`.

### Gemini API key (recommended)

The concierge is the core feature, and it needs a key to do real RAG grounding. Get one free at [Google AI Studio](https://aistudio.google.com/app/apikey) (about two minutes, no credit card), then paste it into `.env` as `GEMINI_API_KEY=`.

Without a key the app still starts and every other module works, but the concierge drops to a labelled offline mode: a keyword matcher returning one templated card, with no RAG grounding and no taste-profile updates. It is a safety net for network and quota failures, not an equivalent of the real concierge.

`FLASK_SECRET_KEY` signs session cookies. If the setting is missing, empty, or still the placeholder, the app generates a key for the current process. Logins end on restart unless you set a persistent key. Setup works with the template values.

---

## Tests

```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

94 tests, all passing. They run at integration level against an isolated temporary SQLite database created and destroyed per test, covering database constraints, authentication and CSRF, catalog filtering, booking and pricing arithmetic, the concierge's RAG and fallback paths, the feedback loop, and the custom error pages. Per-module detail is in section 5 of the project report.

---

## Layout

```text
app.py            # application factory and entry point
database.py       # per-request SQLite connection, PRAGMA foreign_keys = ON
schema.sql        # table definitions
routes.py         # 16 main routes including /booking/<booking_code>, /api/book, /api/chat, /api/feedback, /api/profile/reset-memory
auth.py           # 3 auth routes for register, login, and logout, plus @login_required
seed.py           # populates 12 museums, 12 experiences, demo account
templates/        # 13 Jinja2 templates: base.html plus 12 that extend it
static/css/       # variables, layout, components, utilities
static/js/        # api, ui, bookingWizard, concierge, profile
tests/            # 94 unittest integration tests
DOCS/             # project report, 1-page proposal, competitor analysis
DOCS/screenshots/ # UI screenshots used in this README
ROADMAP.md        # phased development log
```

---

## Licence

MIT for the source code, see [`LICENSE`](LICENSE). The photographs are not covered: see [`DOCS/IMAGE_CREDITS.md`](DOCS/IMAGE_CREDITS.md).
