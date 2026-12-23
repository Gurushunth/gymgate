from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Recognition:
    min_face_px: int = 48
    min_sharpness: float = 25
    min_frontal: float = 0.35
    samples_per_track: int = 6
    min_votes: int = 2
    unknown_after_samples: int = 4


@dataclass
class Config:
    source: str = "0"
    role: str = "entry"
    fps: float = 4
    max_width: int = 1280
    api_url: str = "http://localhost:8000"
    device_key: str = ""
    timeout_seconds: float = 15
    line: list = field(default_factory=list)
    invert_direction: bool = False
    trigger: str = "auto"
    recognition: Recognition = field(default_factory=Recognition)
    data_dir: str = "./edge-data"
    save_snapshots: bool = True
    # Pushed from the server on every sync/heartbeat
    match_threshold: float = 0.40
    cooldown_minutes: int = 10
    path: Path | None = None

    @property
    def effective_trigger(self) -> str:
        if self.trigger == "auto":
            return "line" if len(self.line) == 2 else "appearance"
        return self.trigger


def load(path: str | Path) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text()) or {}
    cam, api, store = raw.get("camera", {}), raw.get("api", {}), raw.get("storage", {})
    rec = Recognition(**{k: v for k, v in (raw.get("recognition") or {}).items() if k in Recognition.__annotations__})
    return Config(
        source=str(cam.get("source", "0")),
        role=cam.get("role", "entry"),
        fps=float(cam.get("fps", 4)),
        max_width=int(cam.get("max_width", 1280)),
        api_url=api.get("url", "http://localhost:8000").rstrip("/"),
        device_key=api.get("device_key", ""),
        timeout_seconds=float(api.get("timeout_seconds", 15)),
        line=raw.get("line") or [],
        invert_direction=bool(raw.get("invert_direction", False)),
        trigger=raw.get("trigger", "auto"),
        recognition=rec,
        data_dir=store.get("dir", "./edge-data"),
        save_snapshots=bool(store.get("save_snapshots", True)),
        path=path,
    )


def save_line(path: str | Path, line: list) -> None:
    """Update only the line in config.yaml, keeping everything else (and comments above it) intact."""
    path = Path(path)
    text = path.read_text()
    new = f"line: [[{line[0][0]}, {line[0][1]}], [{line[1][0]}, {line[1][1]}]]"
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if ln.startswith("line:"):
            comment = ln[ln.index("#"):] if "#" in ln else ""
            lines[i] = f"{new}  {comment}".rstrip()
            break
    else:
        lines.append(new)
    path.write_text("\n".join(lines) + "\n")
