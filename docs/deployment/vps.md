# VPS Deployment (Paper Mode Only)

This project is safe to deploy only in **paper mode** until a real broker adapter is selected, verified with official docs/credentials, and explicitly enabled.

## Preconditions
- VPS with Docker + Docker Compose plugin.
- Domain/TLS handled by your reverse proxy (nginx/Caddy) if exposed.
- No broker/live secrets configured.
- Keep `TRADING_MODE=paper`, `LIVE_TRADING_ENABLED=false`, `AUTOMATION_ENABLED=false`.

## 1) Copy project and configure env
```bash
cp .env.example .env
# Edit .env: set strong SECRET_KEY, keep paper defaults.
```

## 2) Start services (paper)
```bash
docker compose -f docker-compose.prod.yml up -d --build
```

## 3) Run migrations
```bash
docker compose -f docker-compose.prod.yml exec backend python -m alembic upgrade head
```

## 4) Health check
```bash
curl -f http://localhost:8000/api/health
```

## 5) Backups
- SQLite (default local): copy `backend/data/local/trading.db` while app is stopped, or use `scripts/backup_sqlite.ps1`.
- PostgreSQL (docker): `scripts/backup_postgres.sh`.

## 6) Nginx
Use `deploy/nginx.conf` as a starting point. Serve frontend static build and proxy `/api` to backend. Add TLS and auth before public exposure.

## Do not do
- Do not enable live trading.
- Do not expose `/docs` publicly without auth.
- Do not store secrets in git.
