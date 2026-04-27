# Production-Ready Checklist

## Convert project from dev/prod dual mode to production-only

- [x] 1. Update `app/config.py` — Remove `DevelopmentConfig`, enforce `SECRET_KEY` via env var, set `DEBUG=False`
- [x] 2. Update `run.py` — Default to `production`, remove dev server references
- [x] 3. Delete `create_default_admin.py` — Remove insecure hardcoded-password script; rely on `flask create-admin` CLI
- [x] 4. Create `.env.example` — Template for all required environment variables
- [x] 5. Update `README.md` — Remove dev setup, document production-only deployment
- [x] 6. Run test suite to verify no regressions (24 passed, 3 pre-existing failures in `test_backup.py` unrelated to this change)

