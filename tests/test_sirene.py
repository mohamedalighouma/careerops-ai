from pathlib import Path

import duckdb
import pytest

from backend.sirene import SITES, UNITS, Site, read_sites

SIREN = "001234567"
UNIT = (SIREN, "A", "O", "Synthetic", "62.01Z", "NAFRev2")
SITE = (SIREN, SIREN + "00001", "A", "O", "34172", "Sample", "34000")


def stock(path: Path, columns: tuple[str, ...], rows: list[tuple]) -> Path:
    with duckdb.connect() as db:
        fields = ", ".join(f"{name} VARCHAR" for name in columns)
        db.execute(f"CREATE TABLE stock ({fields})")
        placeholders = ", ".join("?" for _ in columns)
        db.executemany(f"INSERT INTO stock VALUES ({placeholders})", rows)
        db.table("stock").write_parquet(str(path))
    return path


def sample(folder: Path) -> tuple[Path, Path]:
    units = [UNIT]
    sites = [SITE, (SIREN, SIREN + "00002", "A", "O", "34172", "Sample", None)]
    for i, (state, public, name) in enumerate(
        [
            ("C", "O", "Closed"),
            ("A", "P", "Partial"),
            ("A", None, "Unknown"),
            ("A", "O", None),
            ("A", "O", "[ND]"),
        ],
        1,
    ):
        key = f"{i:09d}"
        units.append((key, state, public, name, "62.01Z", "NAFRev2"))
        sites.append((key, key + "00001", *SITE[2:]))
    for i, (state, public, commune) in enumerate(
        [
            ("F", "O", "34172"),
            ("A", "P", "34172"),
            ("A", None, "34172"),
            ("A", "O", "75056"),
        ],
        3,
    ):
        sites.append((SIREN, SIREN + f"{i:05d}", state, public, commune, None, "34000"))
    return stock(folder / "units.parquet", UNITS, units), stock(
        folder / "sites.parquet", SITES, sites
    )


def test_reconcile(tmp_path: Path) -> None:
    paths = sample(tmp_path)
    batches = list(read_sites(*paths, batch_size=1))
    assert len(batches) == 2
    assert sorted(batch[0] for batch in batches) == [
        Site(SIREN, "Synthetic", "62.01Z", SIREN + "00001", "Sample", "34000", "34172"),
        Site(SIREN, "Synthetic", "62.01Z", SIREN + "00002", "Sample", None, "34172"),
    ]
    assert next(iter(read_sites(*paths, department="75")))[0].siret == SIREN + "00006"


@pytest.mark.parametrize(
    ("unit", "site", "message"),
    [
        ((*UNIT[:-1], "NAF2025"), SITE, "NAFRev2"),
        ((*UNIT[:-2], "bad", "NAFRev2"), SITE, "NAFRev2"),
        (UNIT, (SIREN, "99999999900001", *SITE[2:]), "SIRET"),
    ],
)
def test_bad_input(tmp_path: Path, unit: tuple, site: tuple, message: str) -> None:
    paths = (
        stock(tmp_path / "u.parquet", UNITS, [unit]),
        stock(tmp_path / "s.parquet", SITES, [site]),
    )
    with pytest.raises(ValueError, match=message):
        list(read_sites(*paths))


def test_missing_column(tmp_path: Path) -> None:
    path = stock(tmp_path / "u.parquet", UNITS[:-1], [UNIT[:-1]])
    with pytest.raises(ValueError, match="nomenclature"):
        list(read_sites(path, path))


def test_invalid_department_and_batch(tmp_path: Path) -> None:
    for args in [("3%", 1), ("34", 0), ("34", 10001)]:
        with pytest.raises(ValueError):
            list(read_sites(tmp_path, tmp_path, *args))
