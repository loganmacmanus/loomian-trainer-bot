"""Session statistics built from the bot's events (see Bot.on_event)."""
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class SessionStats:
    started_at: float                       # wall-clock time.time() of the session start
    ended_at: Optional[float] = None
    fights: int = 0                         # fights won
    levels_first: List[int] = field(default_factory=list)
    levels_last: List[int] = field(default_factory=list)
    xp_gained: int = 0                      # sum of the '+N XP' lines read
    xp_unknown: int = 0                     # fights won whose XP couldn't be read
    stop_reason: Optional[str] = None
    paused_s: float = 0.0                   # time spent paused (left out of the rates)
    _paused_since: Optional[float] = field(default=None, repr=False)
    _xp_by_fight: Dict[int, int] = field(default_factory=dict, repr=False)
    _won: set = field(default_factory=set, repr=False)

    def apply(self, kind: str, data: dict, now: float) -> None:
        """Update from one bot event. Unknown kinds are ignored."""
        data = data or {}
        if kind == "fight_won":
            self.fights += 1
            n = data.get("fight")
            self._won.add(n)
            if n not in self._xp_by_fight:
                self.xp_unknown += 1
        elif kind == "levels":
            levels = [int(v) for v in data.get("levels", [])]
            if levels:
                if not self.levels_first:
                    self.levels_first = list(levels)
                self.levels_last = list(levels)
        elif kind == "xp":
            n = data.get("fight")
            values = [int(v) for v in data.get("xp", [])]
            if values and n not in self._xp_by_fight:   # once per fight
                self._xp_by_fight[n] = sum(values)
                self.xp_gained += sum(values)
                if n in self._won and self.xp_unknown > 0:   # read after the win was counted
                    self.xp_unknown -= 1
        elif kind == "paused":
            if self._paused_since is None:
                self._paused_since = now
        elif kind == "resumed":
            if self._paused_since is not None:
                self.paused_s += max(0.0, now - self._paused_since)
                self._paused_since = None
        elif kind == "stopped":
            self.apply("resumed", {}, now)
            if self.ended_at is None:
                self.ended_at = now
            if self.stop_reason is None:
                self.stop_reason = data.get("reason")

    def levels_gained(self) -> int:
        """Levels gained by the whole party since the first reading this session."""
        return sum(max(0, b - a) for a, b in zip(self.levels_first, self.levels_last))

    def active_s(self, now: float) -> float:
        end = self.ended_at if self.ended_at is not None else now
        paused = self.paused_s
        if self._paused_since is not None and self.ended_at is None:
            paused += max(0.0, now - self._paused_since)
        return max(0.0, end - self.started_at - paused)

    def per_hour(self, value: float, now: float) -> float:
        """`value` per hour of active (not paused) time; 0.0 before a minute has passed."""
        secs = self.active_s(now)
        if secs < 60:
            return 0.0
        return value * 3600.0 / secs
