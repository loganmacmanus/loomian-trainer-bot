"""Bot settings, stored as JSON."""
import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Optional, Tuple, Union


DEFAULT_MOVE = "Mega Punch"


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
    # Where the trainer stands, as fractions (x, y) of the screen; set with
    # "Set trainer spot" and updated by the bot whenever a click starts a fight.
    trainer_spot: Optional[Tuple[float, float]] = None
    # The move the bot picks from the move list, matched by name (OCR, then a template).
    move_name: str = DEFAULT_MOVE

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
        spot = kwargs.get("trainer_spot")
        if spot is not None:
            fx, fy = (float(v) for v in spot)
            kwargs["trainer_spot"] = (fx, fy) if 0 <= fx <= 1 and 0 <= fy <= 1 else None
        if "move_name" in kwargs:
            name = kwargs["move_name"]
            kwargs["move_name"] = (" ".join(name.split()) if isinstance(name, str)
                                   and name.strip() else DEFAULT_MOVE)
        return cls(**kwargs)

    def save(self, path: Union[str, Path]) -> None:
        data = asdict(self)
        data["break_len_min"] = list(self.break_len_min)
        if self.trainer_spot is not None:
            data["trainer_spot"] = list(self.trainer_spot)
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
