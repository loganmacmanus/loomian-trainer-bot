"""Bot settings, stored as JSON."""
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Tuple, Union


@dataclass
class Config:
    party_size: int = 7            # Loomian Legacy parties hold 7
    target_level: int = 55
    unknown_timeout_s: float = 25
    human: bool = True
    session_minutes: float = 0     # 0 = no session limit
    break_every_min: float = 0     # 0 = no breaks
    break_len_min: Tuple[float, float] = (1, 3)
    poll_s: float = 0.3

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Config":
        """Read settings from JSON; a missing file gives defaults, unknown keys are ignored."""
        path = Path(path)
        if not path.is_file():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if "break_len_min" in kwargs:
            lo, hi = kwargs["break_len_min"]
            kwargs["break_len_min"] = (lo, hi)
        return cls(**kwargs)

    def save(self, path: Union[str, Path]) -> None:
        data = asdict(self)
        data["break_len_min"] = list(self.break_len_min)
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
