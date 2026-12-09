# Chapter 10 — Frontend, Deployment and Production Security

## Implemented
- React + TypeScript + Vite dashboard (`frontend/`).
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) and restricted CORS in `src/sentinel_ai/main.py`.
- Multi-stage `Dockerfile.api`, `Dockerfile.worker`, `frontend/Dockerfile`, and `.dockerignore`.
- Least-privilege GitHub Actions CI workflow (`.github/workflows/ci.yml`).
- Smoke load test (`scripts/load_test.py`), `README.md`, `docs/THREAT_MODEL.md`, `docs/DEPLOYMENT.md`, `docs/INTERVIEW_PREP.md`, and `tests/test_security.py`.
