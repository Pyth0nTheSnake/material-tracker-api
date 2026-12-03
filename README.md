# Material Tracker API

A FastAPI backend service for tracking inventory materials, low-stock thresholds, stock adjustments, and stock movement history using SQLAlchemy and SQLite.

## Features

- **CRUD Operations:** Create, list, inspect, update (`PATCH`), and delete materials.
- **Search & Filtering:** Filter materials by search query (`q`), warehouse/site `location`, or `low_stock`.
- **Low-Stock Alerts:** Define `min_quantity` per material and query `GET /materials/low-stock`.
- **Stock Adjustments & History:** Adjust stock quantities (`POST /materials/{material_id}/adjust`) with negative-stock protection and view movement history (`GET /materials/{material_id}/movements`).

## Setup & Run Locally

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install fastapi uvicorn sqlalchemy pydantic
uvicorn app.main:app --reload
