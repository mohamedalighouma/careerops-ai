# Local infrastructure

Use the [startup guide](../README.md). Only the API publishes a loopback port.
PostgreSQL uses a local bootstrap account for migrations. The API has no database credentials.

Revision 0001 establishes Alembic tracking only. To roll back this baseline on a
disposable development instance at 0001, stop the API with `docker compose stop api`,
then run `docker compose run --rm migrate alembic downgrade base`.
The empty version table remains. Restore with `docker compose run --rm migrate alembic upgrade head`.
Review later migrations separately before any downgrade.
