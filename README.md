# Material Tracker API 🏗️

Multi-site construction warehouse inventory and material tracking system built with FastAPI, SQLAlchemy, and a dark-mode single-page web interface.

### 🛠️ Tech Stack
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Database:** SQLite (`materials.db`)
- **Authentication:** Custom PBKDF2-HMAC password hashing & token-based session auth
- **Frontend:** Vanilla HTML5, CSS3, JavaScript (`static/index.html`)

### ⚙️ Implemented Features
- **Role-Based Access Control (RBAC):** Strict separation between `admin` and `worker` roles enforced at the API and UI layers.
- **Multi-Site Scoping:** Admins manage all construction sites and user permissions; workers are restricted to their assigned site lists.
- **Inventory & Stock Tracking:** Site-level material balances, unit tracking, and logged stock movements.
- **Admin Management UI:** Built-in **Users & Sites** dashboard modal for creating accounts, assigning roles, and scoping site access.
- **Dark-Mode Web Client:** Single-page interface served directly by FastAPI with zero frontend build step.

### 📁 Project Structure
```text
material-tracker-api/
├── app/
│   ├── database.py      # SQLite engine & session management
│   ├── models.py        # SQLAlchemy ORM models (Users, Sites, Materials, Logs)
│   ├── schemas.py       # Pydantic request/response validation schemas
│   └── main.py          # FastAPI routes, auth middleware & static file serving
├── static/
│   └── index.html       # Dark-mode single-page dashboard & login UI
├── materials.db         # Local SQLite database (auto-initialized on startup)
└── README.md
```

### 🚀 Local Setup

1. **Create & activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install fastapi uvicorn sqlalchemy pydantic
   ```

3. **Run the server:**
   ```powershell
   uvicorn app.main:app --reload
   ```

4. **Open in browser:**
   - App UI: `http://127.0.0.1:8000`
   - Interactive API Docs (Swagger): `http://127.0.0.1:8000/docs`

### 🗺️ Roadmap
- [x] Authentication & PBKDF2 password security
- [x] Role-based access control (`admin` / `worker`) & site scoping
- [x] Users & Sites management dashboard
- [ ] Inter-site material transfers (`Prenos`) with driver/carrier tracking and draft/send/receive states
- [ ] Printable delivery manifest (`Otpremnica`) generation
