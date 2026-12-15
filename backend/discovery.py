"""Offline directory evidence for active SIRENE companies."""

import re
from datetime import UTC, datetime
from typing import NamedTuple
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field

from backend.schema import companies, domain_checks

PROVIDER = "fixture-directory-v1"


class Reference(BaseModel):
    """A synthetic directory entry and its canonical legal notice."""

    model_config = ConfigDict(
        strict=True,
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )
    siren: str | None = Field(pattern=r"^[0-9]{9}$")
    legal_name: str = Field(min_length=1, max_length=256, pattern=r"^[^\x00-\x1f]+$")
    url: str = Field(
        pattern=r"^https://[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?\.invalid/legal$"
    )

    @property
    def domain(self) -> str:
        return self.url.removeprefix("https://").removesuffix("/legal")


class Decision(NamedTuple):
    status: str
    reason: str
    domain: str | None = None


def _name(value: str) -> str:
    return " ".join(value.casefold().split())


def decide(
    siren: str, name: str, existing: str | None, rows: list[Reference]
) -> Decision:
    if not rows:
        return Decision("uncertain", "no_results")
    if any(row.siren is not None and row.siren != siren for row in rows):
        return Decision("conflict", "different_siren")
    if any(_name(row.legal_name) != _name(name) for row in rows):
        return Decision("conflict", "different_name")
    domains = {row.domain for row in rows}
    if len(domains) != 1:
        return Decision("uncertain", "multiple_domains")
    domain = domains.pop()
    if existing is not None and existing != domain:
        return Decision("conflict", "existing_domain")
    if not _name(name) or not any(row.siren == siren for row in rows):
        return Decision("uncertain", "missing_identity")
    return Decision("verified", "siren_and_name", domain)


def discover(
    engine: sa.Engine,
    results: dict[str, list[object]],
    observed: datetime,
    *,
    budget: int,
) -> dict[str, Decision]:
    """One complete fixture result per queried SIREN. Reject oversized batches."""
    if type(budget) is not int or not 1 <= len(results) <= budget <= 50:
        raise ValueError("Invalid discovery budget")
    if observed.utcoffset() is None or observed > datetime.now(UTC):
        raise ValueError("Invalid observation time")
    observed = observed.astimezone(UTC)
    directory = {}
    for siren, page in results.items():
        if (
            not isinstance(siren, str)
            or not re.fullmatch(r"[0-9]{9}", siren)
            or not isinstance(page, list)
            or len(page) > 10
        ):
            raise ValueError("Invalid fixture result")
        directory[siren] = [Reference.model_validate(raw) for raw in page]

    decisions = {}
    with engine.begin() as conn:
        targets = conn.execute(
            sa.select(companies)
            .where(
                companies.c.siren.in_(directory.keys()), companies.c.active.is_(True)
            )
            .order_by(companies.c.id)
            .with_for_update()
        ).all()
        if len(targets) != len(directory):
            raise ValueError("Unknown or inactive company")
        for company in targets:
            if observed < company.last_seen_at:
                raise ValueError("Observation predates registry snapshot")
            rows = directory[company.siren]
            decision = decide(company.siren, company.legal_name, company.domain, rows)
            evidence = [row.model_dump() for row in rows]
            latest = conn.execute(_latest(company.id)).first()
            if latest and latest.observed_at >= observed:
                if latest.observed_at == observed and latest.evidence != evidence:
                    raise ValueError("Conflicting replay")
                continue
            conn.execute(
                domain_checks.insert().values(
                    company_id=company.id,
                    registry_at=company.last_seen_at,
                    observed_at=observed,
                    siren=company.siren,
                    legal_name=company.legal_name,
                    provider=PROVIDER,
                    evidence=evidence,
                    **decision._asdict(),
                )
            )
            decisions[company.siren] = decision
    return decisions


def _latest(company_id: sa.ColumnElement | UUID) -> sa.Select:
    return (
        sa.select(domain_checks)
        .where(domain_checks.c.company_id == company_id)
        .order_by(domain_checks.c.observed_at.desc())
        .limit(1)
    )


def verified_domain(conn: sa.Connection, siren: str) -> str | None:
    return conn.scalar(current_domain(siren))


def current_domain(siren: str) -> sa.Select:
    return verified_domains().where(companies.c.siren == siren)


def verified_domains() -> sa.Select:
    """Filter only after choosing the latest decision so conflicts revoke visibility."""
    company = companies.c
    latest = _latest(company.id).correlate(companies).lateral()
    check = latest.c
    return (
        sa.select(check.domain, check.company_id, check.observed_at)
        .select_from(companies.join(latest, sa.true()))
        .where(
            company.active.is_(True),
            company.siren == check.siren,
            company.legal_name == check.legal_name,
            company.last_seen_at == check.registry_at,
            sa.or_(company.domain.is_(None), company.domain == check.domain),
            check.status == "verified",
            check.provider == PROVIDER,
        )
    )
