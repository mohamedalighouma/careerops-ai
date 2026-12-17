"""Small offline concept vocabulary for bilingual retrieval, without model downloads."""

import re

from backend.skills import ALIASES


def _concepts() -> tuple[re.Pattern[str], ...]:
    groups: dict[str, list[str]] = {}
    for alias, skill in ALIASES.items():
        groups.setdefault(skill, []).append(alias)
    groups.update(
        {
            "reliability": ["fiabilité", "reliability", "sre"],
            "observability": ["observabilité", "observability"],
            "monitoring": ["supervision", "monitoring"],
            "deployment": ["déploiement", "deployment"],
            "automation": ["automatisation", "automation"],
            "security": ["sécurité", "security"],
            "network": ["réseau", "réseaux", "network", "networks"],
            "production": ["production", "exploitation"],
            "platform": ["plateforme", "plate-forme", "platform"],
        }
    )
    return tuple(
        re.compile(
            r"(?<!\w)(?:" + "|".join(re.escape(a) for a in aliases) + r")(?!\w)",
            re.IGNORECASE,
        )
        for aliases in groups.values()
    )


_PATTERNS = _concepts()


class ConceptEncoder:
    """Binary concept presence. A query and passage with no shared terms score zero."""

    def tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, text: str) -> tuple[float, ...]:
        prefix, separator, body = text.partition(": ")
        if (
            prefix not in ("query", "passage")
            or not separator
            or self.tokens(text) > 512
        ):
            raise ValueError("Invalid concept input")
        hits = tuple(float(p.search(body) is not None) for p in _PATTERNS)
        # Separate unknown axes avoid a zero norm or a spurious unknown match.
        unknown = not any(hits)
        return (
            *hits,
            float(unknown and prefix == "query"),
            float(unknown and prefix == "passage"),
        )
