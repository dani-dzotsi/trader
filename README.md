# Adaptive Forex AI

Autonomous, machine-learning-assisted Forex swing-trading system for **EURUSD** on **Exness MetaTrader 5** (demo-first, risk-gated modular Python monolith).

## Prerequisites

- **Ubuntu** (local development)
- [`uv`](https://docs.astral.sh/uv/) (manages Python 3.12 and dependencies)
- **Docker** and **Docker Compose** (local PostgreSQL 16)

## Local Setup

1. **Install Python 3.12 and sync dependencies:**
   ```bash
   uv python install 3.12
   uv sync
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   > Never commit `.env` or real broker credentials. `TRADING_ENABLED` defaults to `false` and `TRADING_MODE` defaults to `demo`.

3. **Start PostgreSQL:**
   ```bash
   docker compose up -d
   docker compose ps
   ```

## Running the API

```bash
uv run uvicorn app.main:app --reload
```

- Health check: `http://127.0.0.1:8000/health`
- OpenAPI docs: `http://127.0.0.1:8000/docs`

## Testing & Linting

```bash
uv run pytest -v
uv run ruff check .
```
