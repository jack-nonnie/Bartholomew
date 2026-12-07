"""Loads project YAML files (character, style, personality, episode, models)."""
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent


def load(rel: str) -> dict:
    with open(ROOT / rel) as f:
        return yaml.safe_load(f)


def character() -> dict:
    return load("character/character.yaml")


def models() -> dict:
    return load("config.yaml")


def episode(name: str) -> dict:
    ep = load(f"episodes/{name}.yaml")
    ep["_name"] = name
    return ep


FRAME_SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080)}
FRAME_WORDS = {"9:16": "Vertical 9:16 frame", "1:1": "Square 1:1 frame", "16:9": "Horizontal 16:9 frame"}


def aspect(ep: dict | None = None) -> str:
    """Episode's frame shape: its own `aspect:` if set, else the series default in config.yaml."""
    a = (ep or {}).get("aspect") or models()["defaults"]["aspect_ratio"]
    if a not in FRAME_SIZES:
        raise SystemExit(f"Unsupported aspect {a!r}; use one of {list(FRAME_SIZES)}")
    return a


def style(sid: str) -> dict:
    return load(f"styles/{sid}.yaml")


def personality(pid: str) -> dict:
    return load(f"personalities/{pid}.yaml")


def out_dir(ep_name: str) -> Path:
    d = ROOT / "output" / ep_name
    d.mkdir(parents=True, exist_ok=True)
    return d
