"""Character sheets: who the companion is. Stored as TOML, one file per character."""
from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .moods import LEVELS, MOODS, level_index

BUNDLED_DIR = Path(__file__).resolve().parent.parent / "characters"
MIN_AGE = 18


class CharacterError(ValueError):
    pass


@dataclass
class Voice:
    piper_model: str = ""   # empty = use [models].piper_model
    speaker: int | None = None
    length_scale: float = 1.0
    noise_scale: float = 1.0  # multiplier on the mood's value


@dataclass
class Character:
    name: str
    age: int
    pronouns: str = ""
    tagline: str = ""
    appearance: str = ""
    backstory: str = ""
    personality: list[str] = field(default_factory=list)
    speaking_style: str = ""
    humour: str = ""
    opinions: list[str] = field(default_factory=list)
    likes: list[str] = field(default_factory=list)
    dislikes: list[str] = field(default_factory=list)
    relationship: str = ""
    example_lines: list[str] = field(default_factory=list)
    default_mood: str = "warm"
    moods: list[str] = field(default_factory=list)  # empty = every mood
    max_content_level: str = "adult"
    voice: Voice = field(default_factory=Voice)

    @property
    def key(self) -> str:
        return self.name.lower()

    def validate(self) -> "Character":
        if not self.name.strip():
            raise CharacterError("character needs a name")
        if not isinstance(self.age, int) or self.age < MIN_AGE:
            raise CharacterError(f"{self.name}: characters must be adults (age {MIN_AGE}+), got {self.age!r}")
        level_index(self.max_content_level)
        for m in [self.default_mood, *self.moods]:
            if m not in MOODS:
                raise CharacterError(f"{self.name}: unknown mood {m!r}; choose from {sorted(MOODS)}")
        if self.moods and self.default_mood not in self.moods:
            raise CharacterError(f"{self.name}: default_mood must be one of its moods")
        return self

    def allowed_moods(self, level: str) -> list[str]:
        cap = level_index(level)
        names = self.moods or list(MOODS)
        return [m for m in names if level_index(MOODS[m].min_level) <= cap]

    # -- io ----------------------------------------------------------------
    @classmethod
    def from_dict(cls, data: dict) -> "Character":
        data = dict(data)
        voice = Voice(**data.pop("voice", {}))
        known = cls.__dataclass_fields__.keys()
        unknown = set(data) - set(known)
        if unknown:
            raise CharacterError(f"unknown character fields: {sorted(unknown)}")
        return cls(voice=voice, **data).validate()

    @classmethod
    def load(cls, path: Path) -> "Character":
        with path.open("rb") as f:
            return cls.from_dict(tomllib.load(f))

    def to_toml(self) -> str:
        def val(v):
            if isinstance(v, list):
                return "[\n" + "".join(f"  {json.dumps(x, ensure_ascii=False)},\n" for x in v) + "]"
            if isinstance(v, str):
                return json.dumps(v, ensure_ascii=False)
            return json.dumps(v)

        lines = []
        for k in self.__dataclass_fields__:
            if k == "voice":
                continue
            lines.append(f"{k} = {val(getattr(self, k))}")
        lines.append("\n[voice]")
        for k, v in vars(self.voice).items():
            if v is not None:
                lines.append(f"{k} = {val(v)}")
        return "\n".join(lines) + "\n"


def search_dirs(user_dir: str | Path | None) -> list[Path]:
    dirs = []
    if user_dir:
        dirs.append(Path(user_dir).expanduser())
    dirs.append(BUNDLED_DIR)
    return dirs


def available(user_dir: str | Path | None) -> dict[str, Path]:
    """name (lowercase) -> file; user characters override bundled ones."""
    found: dict[str, Path] = {}
    for d in reversed(search_dirs(user_dir)):
        if d.is_dir():
            for p in sorted(d.glob("*.toml")):
                found[p.stem.lower()] = p
    return found


def find(name: str, user_dir: str | Path | None) -> Character:
    chars = available(user_dir)
    p = chars.get(name.lower())
    if not p:
        raise CharacterError(f"no character named {name!r}; available: {', '.join(sorted(chars)) or 'none'}")
    return Character.load(p)
