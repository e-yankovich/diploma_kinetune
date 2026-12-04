## What and why

<!-- Short description of the change and the requirement or user story it serves (e.g. US3.2, BR9). -->

## Checklist

- [ ] All CI checks are green (lint, tests, coverage >= 70 %, audit, e2e, SonarCloud quality gate, images)
- [ ] New or changed behaviour has tests
- [ ] Documentation updated in the same change (`docs/`, README)
- [ ] Schema change: a new Alembic migration with `upgrade` and `downgrade`; `docs/database/` updated
- [ ] No secrets, personal data or client IP addresses in code, logs or test data
- [ ] API change: `docs/api/schemas/openapi.json` regenerated and the changelog updated
