"""Read-only aggregate reporting for the configured fixture database."""

import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from backend.collection.accounting import reservation_usage
from backend.database import database_url
from backend.discovery_coverage import discovery_coverage


def _instant(value: str) -> datetime:
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("Timezone required")
    return instant.astimezone(UTC)


def _reservations(conn: sa.Connection, start: datetime, end: datetime) -> dict:
    rows = reservation_usage(conn, "lever", start, end)
    return {
        "provider": "lever",
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "outcomes": {
            row.outcome: {
                "reservations": row.reservations,
                "reserved_requests": row.requests,
                "reserved_credits": row.credits,
                "measured_attempts": row.measured_attempts,
                "unmeasured_reservations": row.unmeasured,
            }
            for row in rows
        },
    }


def main(args: list[str]) -> int:
    window = None
    if args != ["--fixtures"]:
        try:
            if len(args) != 4 or args[:2] != ["--fixtures", "--reservations"]:
                raise ValueError
            start, end = _instant(args[2]), _instant(args[3])
            if not timedelta(0) < end - start <= timedelta(days=1):
                raise ValueError
            window = (start, end)
        except (ValueError, OverflowError):
            print(
                "Usage: python -m backend.coverage_report --fixtures [--reservations START END] (timezone-aware ISO timestamps, up to 24 hours)",
                file=sys.stderr,
            )
            return 2
    try:
        engine = sa.create_engine(database_url(), connect_args={"connect_timeout": 5})
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("SET TRANSACTION READ ONLY")
                conn.exec_driver_sql("SET LOCAL statement_timeout = '30s'")
                if window:
                    data = _reservations(conn, *window)
                else:
                    report = discovery_coverage(conn)
                    data = asdict(report)
                    data["observed_at"] = report.observed_at.astimezone(UTC).isoformat()
        finally:
            engine.dispose()
    except (KeyError, ValueError, OverflowError, sa.exc.SQLAlchemyError):
        print(
            "Coverage unavailable. Check fixture database settings and migrations.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps({"schema_version": 1, **data}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
