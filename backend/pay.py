"""Offline recognition of explicit euro terms in isolated offer clauses."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

_NUMBER = r"(?:[0-9]{1,3}(?:[ ,\u202f\xa0][0-9]{3}){1,2}|[0-9]{1,8})(?:[.,][0-9]{1,2})?"
_TERM = re.compile(
    rf"(?:(?P<label>CDI|mission|salary|freelance|supplier rate|TJM fournisseur|client budget|budget client) +)?"
    rf"(?:(?P<bound>dès|from|jusqu['’]à|up to) +)?"
    rf"(?P<prefix>€)? *(?P<a>{_NUMBER})"
    rf"(?: *(?:–|-|à|to) *(?P<b>{_NUMBER}))?"
    r" *(?P<k>k)? *(?P<suffix>€|EUR)?"
    r"(?: *(?P<basis>brut|gross|net|HT|TTC))?"
    r" *(?P<unit>annuels?|per year|/year|mensuel|per month|/month|/jour|/j|/day|per day)"
    r"(?: +(?P<fixed>fixe|fixed))?(?: +sur +(?P<months>12|13) +mois)?"
    r"(?P<contract> +freelance)?"
    r"(?: *\+ *(?:bonus +(?P<cap_en>up to +)?(?P<en>[0-9]{1,3}(?:\.[0-9]{1,2})?) *%"
    r"|(?P<cap_fr>jusqu['’]à +)?(?P<fr>[0-9]{1,3}(?:,[0-9]{1,2})?) *% +variable))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class EuroTerm:
    version: str
    source: str
    observed: datetime
    span: tuple[int, int]
    lower_cents: int | None
    upper_cents: int | None
    period: str
    basis: str | None
    fixed: bool
    payments: int | None
    kind: str
    recipient: str | None
    bonus_bps: int | None
    bonus_ceiling: bool


def _cents(value: str, thousands: bool) -> int:
    number = re.sub(r"\s|,(?=[0-9]{3})", "", value).replace(",", ".")
    return int(Decimal(number) * (100000 if thousands else 100))


def extract_euros(
    text: str, version: str, source: str, observed: datetime
) -> list[EuroTerm]:
    """Accept whole clauses only. Unknown terms remain undisclosed."""
    if not version.strip() or not source.strip() or observed.utcoffset() is None:
        raise ValueError("Version, source and timezone required")
    result = []
    for part in re.finditer(r"[^;\n]+", text):
        clause = part.group().strip()
        if len(clause) > 160:
            continue
        start = part.start() + part.group().index(clause)
        separators = list(re.finditer(r" +(?:ou|or) +", clause, re.IGNORECASE))
        if separators:
            if len(separators) == 1:
                sep = separators[0]
                left = extract_euros(clause[: sep.start()], version, source, observed)
                right = extract_euros(clause[sep.end() :], version, source, observed)
                if left and right:
                    for term, offset in [
                        (left[0], start),
                        (right[0], start + sep.end()),
                    ]:
                        a, b = term.span
                        result.append(replace(term, span=(a + offset, b + offset)))
            continue
        match = _TERM.fullmatch(clause)
        if not match or bool(match["prefix"]) == bool(match["suffix"]):
            continue
        bound = (match["bound"] or "").lower()
        if bound and match["b"]:
            continue
        if match["k"] and any(
            re.search(r"[ ,\u202f\xa0][0-9]{3}", value)
            for value in (match["a"], match["b"] or "")
        ):
            continue
        low = _cents(match["a"], bool(match["k"]))
        high = _cents(match["b"] or match["a"], bool(match["k"]))
        unit = match["unit"].lower()
        period = (
            "year"
            if unit.startswith("ann") or unit.endswith("year")
            else (
                "month" if unit.startswith("mens") or unit.endswith("month") else "day"
            )
        )
        basis = (match["basis"] or "").lower()
        if not 0 < low <= high or (
            basis and (basis in {"ht", "ttc"}) != (period == "day")
        ):
            continue
        if period == "day" and (match["months"] or match["fixed"]):
            continue
        label = (match["label"] or "").lower()
        if period == "day" and label in {"cdi", "salary"}:
            continue
        kind = "salary"
        recipient = None
        if period == "day":
            kind = "day_rate"
            if label in {"supplier rate", "tjm fournisseur"}:
                kind, recipient = "supplier_rate", "supplier"
            elif label in {"budget client", "client budget"}:
                kind = "client_budget"
        elif label not in {"", "cdi", "salary"} or match["contract"]:
            continue
        bonus = match["en"] or match["fr"]
        bps = _cents(bonus, False) if bonus else None
        if bps is not None and (not match["fixed"] or not 0 < bps <= 10000):
            continue
        result.append(
            EuroTerm(
                version,
                source,
                observed,
                (start, start + len(clause)),
                None if bound.startswith(("jusqu", "up")) else low,
                None if bound in {"dès", "from"} else high,
                period,
                "gross" if basis == "brut" else basis or None,
                bool(match["fixed"]),
                int(match["months"]) if match["months"] else None,
                kind,
                recipient,
                bps,
                bool(match["cap_en"] or match["cap_fr"]),
            )
        )
    return result


def annual_floor(terms: tuple[EuroTerm, ...], minimum_eur: int) -> bool | None:
    """Compare a whole-euro annual fixed gross minimum. Unknown requires review."""
    if type(minimum_eur) is not int or minimum_eur <= 0:
        raise ValueError("Expected a positive whole-euro minimum")
    salaries = [t for t in terms if t.kind == "salary"]
    if len(salaries) != 1:
        return None
    term = salaries[0]
    if not term.fixed or term.period != "year" or term.basis != "gross":
        return None
    target = minimum_eur * 100
    if term.upper_cents is not None and term.upper_cents < target:
        return False
    if term.lower_cents is not None and term.lower_cents >= target:
        return True
    return None
