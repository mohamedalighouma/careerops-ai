"""Read local SIRENE stock files without contacting providers."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

import duckdb

UNITS = (
    "siren",
    "etatAdministratifUniteLegale",
    "statutDiffusionUniteLegale",
    "denominationUniteLegale",
    "activitePrincipaleUniteLegale",
    "nomenclatureActivitePrincipaleUniteLegale",
)
SITES = (
    "siren",
    "siret",
    "etatAdministratifEtablissement",
    "statutDiffusionEtablissement",
    "codeCommuneEtablissement",
    "libelleCommuneEtablissement",
    "codePostalEtablissement",
)


class Site(NamedTuple):
    siren: str
    legal_name: str
    naf_code: str | None
    siret: str
    city: str | None
    postal_code: str | None
    commune: str


def _stock(
    db: duckdb.DuckDBPyConnection, path: Path, columns: tuple[str, ...], view: str
) -> None:
    path = path.resolve(strict=True)
    if (
        not path.is_file()
        or path.suffix.lower() != ".parquet"
        or any(c in str(path) for c in "*?[]")
    ):
        raise ValueError("Expected one local Parquet file")
    relation = db.read_parquet(str(path), hive_partitioning=False)
    schema = dict(zip(relation.columns, relation.types, strict=True))
    for name in columns:
        if str(schema.get(name)) != "VARCHAR":
            raise ValueError(f"{view} requires text column {name}")
    relation.project(", ".join(columns)).create_view(view)


def read_sites(
    units: Path, sites: Path, department: str = "34", batch_size: int = 2000
) -> Iterator[list[Site]]:
    """Yield fully public, active legal entities with eligible local sites."""
    if not re.fullmatch(r"(?:0[1-9]|[1-8][0-9]|9[0-5]|2[AB]|97[1-6])", department):
        raise ValueError("Expected a department code")
    if not 1 <= batch_size <= 10000:
        raise ValueError("Invalid batch size")
    with duckdb.connect(
        config={
            "threads": 2,
            "memory_limit": "512MB",
            "autoload_known_extensions": False,
            "autoinstall_known_extensions": False,
        }
    ) as db:
        _stock(db, units, UNITS, "units")
        _stock(db, sites, SITES, "sites")
        result = db.execute(
            """
            SELECT u.siren, trim(denominationUniteLegale),
                   nullif(trim(activitePrincipaleUniteLegale), ''),
                   s.siret, libelleCommuneEtablissement, codePostalEtablissement,
                   codeCommuneEtablissement, nomenclatureActivitePrincipaleUniteLegale
            FROM sites s JOIN units u USING (siren)
            WHERE etatAdministratifUniteLegale = 'A'
              AND etatAdministratifEtablissement = 'A'
              AND statutDiffusionUniteLegale = 'O'
              AND statutDiffusionEtablissement = 'O'
              AND trim(denominationUniteLegale) NOT IN ('', '[ND]')
              AND starts_with(codeCommuneEtablissement, ?)
              AND regexp_full_match(codeCommuneEtablissement, '([0-9]{2}|2[AB])[0-9]{3}')
        """,
            [department],
        )
        while rows := result.fetchmany(batch_size):
            batch = []
            for siren, name, naf, siret, city, postal, commune, version in rows:
                if version != "NAFRev2" or (
                    naf and not re.fullmatch(r"[0-9]{2}\.[0-9]{2}[A-Z]", naf)
                ):
                    raise ValueError("Expected NAFRev2 version and code format")
                if not re.fullmatch("[0-9]{9}", siren) or not re.fullmatch(
                    siren + "[0-9]{5}", siret or ""
                ):
                    raise ValueError("Invalid SIREN/SIRET relationship")
                batch.append(Site(siren, name, naf, siret, city, postal, commune))
            yield batch
