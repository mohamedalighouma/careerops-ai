"""Small, bounded worker settings stored outside the repository."""

import json
from dataclasses import dataclass
from pathlib import Path

from lever import Blocked


@dataclass(frozen=True)
class Settings:
    max_attempts: int = 3
    min_seconds_between_applications: int = 5
    max_retry_delay_seconds: int = 300

    @classmethod
    def load(cls, home: Path) -> "Settings":
        path = home / "settings.json"
        if not path.exists():
            return cls()
        try:
            values = json.loads(path.read_text(encoding="utf-8-sig"))
            result = cls(**values)
            for value, low, high in (
                (result.max_attempts, 1, 10),
                (result.min_seconds_between_applications, 1, 3600),
                (result.max_retry_delay_seconds, 30, 86400),
            ):
                if type(value) is not int or not low <= value <= high:
                    raise ValueError
            return result
        except (OSError, ValueError, TypeError) as error:
            raise Blocked("INVALID_SETTINGS") from error
