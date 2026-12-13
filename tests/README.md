# Tests

Run `python -m pytest -q` from the root with the development dependencies installed.
The health tests use an in-process client. CI also starts the Compose stack, checks
the HTTP response and verifies the PostgreSQL revision before and after rollback
on a disposable runner. No provider access or personal data is required.
