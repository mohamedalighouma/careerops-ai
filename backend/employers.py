"""Read-only employer evidence for current synthetic Lever vacancies."""

import re
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import UUID

import sqlalchemy as sa

from backend.collection import Posting
from backend.collection.accounting import valid_commit
from backend.collection.receipts import verified_snapshots
from backend.collection.reservations import registered_owners
from backend.collection.service import posting_digest
from backend.registry import registry_current
from backend.schema import (
    companies,
    fixture_export_blocks,
    fixture_observations,
    ingestion_runs,
    job_sources,
    jobs,
    scan_reservations,
    source_registrations,
    sources,
)

RULES = {
    "direct": {
        "direct employer",
        "employeur direct",
        "hiring for our own team",
        "recrutement pour notre équipe interne",
    },
    "esn": {"esn", "entreprise de services du numérique", "it consulting company"},
    "intermediary": {
        "recruitment agency",
        "cabinet de recrutement",
        "recruiting for our client",
        "recrutement pour notre client",
    },
}


@dataclass(frozen=True)
class ClientClaim:
    name: str
    evidence: str
    siren: str | None = None
    directory_id: UUID | None = None


_CLIENT = re.compile(r"(?i)(?:client(?: final)?|end client)\s*:\s*(.*)")
_PRIVATE = re.compile(
    r"(?i)\b(?:confidentiel(?:le)?|confidential|undisclosed|unnamed|unknown|inconnu|non communiqué|anonyme|anonymous|tbd|n/a)\b"
)


def _client(field: str) -> ClientClaim | None:
    match = _CLIENT.fullmatch(field)
    if not match:
        return None
    name = match[1].strip()
    identifier = re.search(r"(?i)\s+\(SIREN +([0-9]{9})\)$", name)
    if identifier:
        name = name[: identifier.start()].strip()
    if (
        not 2 <= len(name) <= 120
        or _PRIVATE.search(name)
        or "siren" in name.casefold()
        or not any(c.isalpha() for c in name)
        or not all(c.isalnum() or c in " .&'-’" for c in name)
    ):
        return None
    return ClientClaim(name, field, identifier[1] if identifier else None)


@dataclass(frozen=True)
class Assessment:
    category: str
    confidence: str
    evidence: tuple[str, ...]
    reason: str
    client: ClientClaim | None = None

    def conflict_reason(self, direct: bool | None) -> str | None:
        """Declarations can challenge a review but never establish direct hiring."""
        if self.reason == "conflicting_labels":
            return self.reason
        if direct is True:
            if self.reason == "client_disclosure":
                return self.reason
            if self.category in {"esn", "intermediary"}:
                return "direct_review_disputed"
        if direct is False and self.category == "direct":
            return "intermediary_review_disputed"
        return None


def classify(title: str) -> Assessment:
    """Use complete explicit title labels only. Never infer from board identity."""
    parts = [part.strip() for part in title.split("|")]
    matches = [
        (category, part)
        for part in parts
        for category, labels in RULES.items()
        if part.casefold() in labels
    ]
    evidence = tuple(part for _, part in matches)
    classes = {category for category, _ in matches}
    disclosures = [part for part in parts if _CLIENT.match(part)]
    if (
        len(disclosures) > 1
        or (disclosures and "direct" in classes)
        or len(classes) > 1
    ):
        return Assessment("unknown", "none", evidence, "conflicting_labels")
    client = _client(disclosures[0]) if disclosures else None
    if not classes:
        reason = "client_disclosure" if disclosures else "no_explicit_label"
        return Assessment("unknown", "none", (), reason, client)
    return Assessment(
        classes.pop(), "declared", evidence, "explicit_title_label", client
    )


@dataclass(frozen=True)
class Poster:
    company_id: UUID
    siren: str
    legal_name: str
    source_id: UUID
    board_url: str
    checked_at: datetime
    observed_at: datetime
    posting_url: str
    content_hash: str
    channel: str


@dataclass(frozen=True)
class Resolution:
    job_id: UUID
    posters: tuple[Poster, ...]
    relationship: Assessment
    reason: str
    title: str = ""
    location: str | None = None
    contract: str | None = None
    posted_at: datetime | None = None
    first_seen_at: datetime | None = None


def resolve(conn: sa.Connection, job_id: UUID) -> Resolution:
    """Abstain on any unsupported current alias or conflicting legal identity."""
    return resolve_batch(conn, (job_id,))[job_id]


def resolve_batch(
    conn: sa.Connection, job_ids: tuple[UUID, ...]
) -> dict[UUID, Resolution]:
    """Resolve posters in one statement, then optionally look up client claims."""
    if len(job_ids) > 100:
        raise ValueError("At most 100 jobs per page")
    return resolve_shortlist(conn, job_ids)


def resolve_shortlist(
    conn: sa.Connection, job_ids: tuple[UUID, ...]
) -> dict[UUID, Resolution]:
    """Read poster evidence for all three ranked lanes in one statement."""
    if len(job_ids) > 300:
        raise ValueError("At most three lanes of 100 jobs")
    if not job_ids:
        return {}
    rows = conn.execute(_poster_rows(job_ids))
    grouped: dict[UUID, list[sa.Row]] = defaultdict(list)
    for row in rows:
        grouped[row.job_id].append(row)
    page = {key: _resolve(key, grouped[key]) for key in job_ids}
    claims = {
        key: result.relationship.client
        for key, result in page.items()
        if result.relationship.client and result.relationship.client.siren
    }
    if claims:
        directory = {
            row.siren: row
            for row in conn.execute(
                sa.select(
                    companies.c.siren, companies.c.legal_name, companies.c.id
                ).where(
                    companies.c.active.is_(True),
                    registry_current(),
                    companies.c.siren.in_([c.siren for c in claims.values()]),
                )
            )
        }
        for key, claim in claims.items():
            result = page[key]
            row = directory.get(claim.siren)
            if (
                row
                and row.id != result.posters[0].company_id
                and _key(row.legal_name) == _key(claim.name)
            ):
                page[key] = replace(
                    result,
                    relationship=replace(
                        result.relationship, client=replace(claim, directory_id=row.id)
                    ),
                )
    return page


def _active_alias() -> sa.ColumnElement:
    alias = job_sources.c
    return sa.and_(
        alias.closed_at.is_(None),
        alias.missing_scans == 0,
        alias.missing_since.is_(None),
        jobs.c.status.in_(("DISCOVERED", "ACTIVE", "UPDATED", "REOPENED")),
    )


def _poster_rows(job_ids: tuple[UUID, ...] | sa.Select) -> sa.Select:
    alias = job_sources.c
    targets = (
        sa.select(alias.source_id).where(alias.job_id.in_(job_ids)).correlate(None)
    )
    owners = (
        registered_owners(targets)
        .add_columns(sources.c.kind.label("provider"))
        .subquery()
    )
    receipts = fixture_observations.c
    runs = ingestion_runs.c

    charge = scan_reservations.c
    committed = (
        sa.select(sa.literal(True))
        .select_from(
            fixture_observations.join(ingestion_runs).join(
                scan_reservations, charge.run_id == runs.id
            )
        )
        .where(
            valid_commit(),
            runs.id.in_(verified_snapshots(targets)),
            charge.company_id == owners.c.company_id,
            charge.career_at == owners.c.career_at,
            charge.provider == owners.c.provider,
            runs.status == "succeeded",
            runs.scheduled_observed_at >= charge.reserved_at,
            sa.func.isfinite(sources.c.fixture_export_until),
            sources.c.fixture_export_until > sa.func.statement_timestamp(),
            runs.source_id == alias.source_id,
            runs.scheduled_observed_at == alias.observed_at,
            runs.receipt_committed_at == receipts.committed_at,
            receipts.external_id == alias.external_id,
            receipts.job_id == alias.job_id,
            receipts.committed_at >= alias.observed_at,
            ~sa.exists().where(fixture_export_blocks.c.run_id == runs.id),
        )
        .correlate(job_sources, owners, sources)
        .exists()
    )
    return (
        sa.select(
            committed.label("committed"),
            alias.job_id,
            jobs.c.title,
            jobs.c.posted_at,
            jobs.c.first_seen_at,
            jobs.c.location,
            jobs.c.contract,
            jobs.c.company_id.label("existing"),
            jobs.c.last_seen_at,
            alias.source_id,
            alias.observed_at,
            alias.external_id,
            alias.apply_url,
            alias.source_created_at,
            alias.source_updated_at,
            alias.source_discovered_at,
            alias.url,
            alias.content_hash,
            owners.c.company_id,
            owners.c.career_at,
            owners.c.board_url,
            companies.c.siren,
            companies.c.legal_name,
            companies.c.active,
        )
        .select_from(
            job_sources.join(jobs)
            .join(sources)
            .outerjoin(owners, owners.c.source_id == alias.source_id)
            .outerjoin(companies, companies.c.id == owners.c.company_id)
        )
        .where(
            alias.job_id.in_(job_ids),
            _active_alias(),
        )
        .order_by(alias.source_id, alias.external_id)
    )


def _verified_posting(row: sa.Row) -> Posting | None:
    """Reconstruct the Lever payload in the adapter's original UTC representation."""
    if row.source_updated_at is not None or row.source_discovered_at is not None:
        return None
    item = Posting(
        row.external_id,
        row.title,
        row.url,
        row.apply_url,
        row.source_created_at.astimezone(UTC) if row.source_created_at else None,
        row.posted_at.astimezone(UTC) if row.posted_at else None,
    )
    if posting_digest(item) == row.content_hash:
        return item
    # Ingestion retains the previous job date when a new listing omits it.
    # Only expose dates actually present in the current hashed payload.
    if item.posted_at is not None:
        undated = replace(item, posted_at=None)
        if posting_digest(undated) == row.content_hash:
            return undated
    return None


def _resolve(job_id: UUID, rows: list[sa.Row]) -> Resolution:
    def abstain(reason: str) -> Resolution:
        return Resolution(job_id, (), Assessment("unknown", "none", (), reason), reason)

    if not rows:
        return abstain("no_active_posting")
    if any(
        not row.committed
        or not row.company_id
        or not row.active
        or not row.siren
        or row.career_at > row.observed_at
        for row in rows
    ):
        return abstain("unverified_owner")
    if len({row.company_id for row in rows}) != 1 or rows[0].existing not in (
        None,
        rows[0].company_id,
    ):
        return abstain("conflicting_owner")
    if max(row.observed_at for row in rows) != rows[0].last_seen_at:
        return abstain("stale_posting")
    dates = set()
    for row in rows:
        item = _verified_posting(row)
        if item is None:
            return abstain("unverified_content")
        if row.observed_at == row.last_seen_at:
            dates.add(item.posted_at)
    posters = tuple(
        Poster(
            row.company_id,
            row.siren,
            row.legal_name,
            row.source_id,
            row.board_url,
            row.career_at,
            row.observed_at,
            row.url,
            row.content_hash,
            "lever",
        )
        for row in rows
    )
    return Resolution(
        job_id,
        posters,
        classify(rows[0].title),
        "verified_poster",
        rows[0].title,
        rows[0].location,
        rows[0].contract,
        dates.pop() if len(dates) == 1 else None,
        rows[0].first_seen_at,
    )


@dataclass(frozen=True)
class DuplicateSuggestion:
    first: Resolution
    second: Resolution
    requisition: str
    reason: str = "same_poster_and_declared_requisition"


def _key(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


_REFERENCE_LABEL = re.compile(r"(?i:requisition|référence)\b")
_REFERENCE_ID = re.compile(r"(?<![\w-])[A-Za-z0-9][A-Za-z0-9_-]{2,63}(?![\w-])")
_REFERENCE = re.compile(
    _REFERENCE_LABEL.pattern + r"\s*:\s*(" + _REFERENCE_ID.pattern + ")"
)


def title_identity(title: str) -> tuple[str | None, str] | None:
    """Preserve case-sensitive requisitions and require actual role text."""
    parts = [p.strip() for p in title.split("|")]
    refs = [p for p in parts if _REFERENCE_LABEL.match(p)]
    if len(refs) > 1 or classify(title).reason == "conflicting_labels":
        return None
    ref = None
    if refs:
        match = _REFERENCE.fullmatch(refs[0])
        if not match or not re.search("[0-9]", match[1]):
            return None
        ref = match[1]
    rest = [p for p in parts if p not in refs]
    if not any(
        any(c.isalpha() for c in p)
        and not _CLIENT.match(p)
        and not any(p.casefold() in labels for labels in RULES.values())
        for p in rest
    ):
        return None
    return ref, "|".join(_key(p) for p in rest)


def duplicate_suggestions(page: dict[UUID, Resolution]) -> list[DuplicateSuggestion]:
    """Match a complete cohort of verified posters. Never merge job records."""
    if any(len({p.company_id for p in job.posters}) > 1 for job in page.values()):
        return []
    groups: dict[tuple[UUID, str], list[tuple[Resolution, str]]] = defaultdict(list)
    ambiguous = set()
    for job in page.values():
        if not job.posters:
            continue
        identity = title_identity(job.title)
        if (
            identity is None
            or identity[0] is None
            or job.relationship.reason == "conflicting_labels"
        ):
            # An ambiguous third listing cannot turn a group into a unique pair.
            for field in job.title.split("|"):
                field = field.strip()
                if label := _REFERENCE_LABEL.match(field):
                    # A qualifier or second ID can veto a candidate, but
                    # only a complete single reference can create one.
                    for token in _REFERENCE_ID.finditer(field, label.end()):
                        ambiguous.add((job.posters[0].company_id, token[0]))
            continue
        ref, role = identity
        groups[job.posters[0].company_id, ref].append((job, role))
    proposals = []
    for (owner, ref), pairs in sorted(groups.items()):
        if len(pairs) != 2 or (owner, ref) in ambiguous:
            continue
        (a, role_a), (b, role_b) = sorted(pairs, key=lambda pair: pair[0].job_id)
        if (
            a.job_id == b.job_id
            or role_a != role_b
            or _key(a.location) != _key(b.location)
            or _key(a.contract) != _key(b.contract)
        ):
            continue
        proposals.append(DuplicateSuggestion(a, b, ref))
    return proposals


@dataclass(frozen=True)
class DuplicateReview:
    reason: str
    suggestions: tuple[DuplicateSuggestion, ...] = ()


def review_duplicates(
    conn: sa.Connection, company_id: UUID, *, max_aliases: int = 5000
) -> DuplicateReview:
    """Check all active synthetic Lever aliases for this owner in one statement."""
    if type(max_aliases) is not int or not 1 <= max_aliases <= 5000:
        raise ValueError("Invalid duplicate review budget")
    reg = source_registrations.c
    scope = sa.select(reg.source_id).where(reg.company_id == company_id).correlate(None)
    owners = registered_owners(scope).subquery()
    alias = job_sources.c
    candidates = (
        sa.select(alias.job_id)
        .distinct()
        .select_from(
            job_sources.join(jobs).join(owners, owners.c.source_id == alias.source_id)
        )
        .where(owners.c.company_id == company_id, _active_alias())
        .limit(max_aliases + 1)
        .cte("candidate_jobs")
    )
    rows = conn.execute(
        _poster_rows(sa.select(candidates.c.job_id)).limit(max_aliases + 1)
    ).all()
    if len(rows) > max_aliases:
        return DuplicateReview("budget_exceeded")
    if not rows:
        return DuplicateReview("no_eligible_postings")
    grouped: dict[UUID, list[sa.Row]] = defaultdict(list)
    for row in rows:
        grouped[row.job_id].append(row)
    resolved = {key: _resolve(key, group) for key, group in grouped.items()}
    if any(
        not item.posters or item.posters[0].company_id != company_id
        for item in resolved.values()
    ):
        return DuplicateReview("incomplete_evidence")
    return DuplicateReview("complete", tuple(duplicate_suggestions(resolved)))
