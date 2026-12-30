"""Persistent configuration for ZeroReview (~/.config/zeroreview/config.json)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Dict

CONFIG_DIR = os.path.expanduser("~/.config/zeroreview")
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")
CACHE_PATH = os.path.join(CONFIG_DIR, "cache.json")


@dataclass
class Config:
    repo: str = "CardputerZero/packages"
    github_user: str = ""          # Optional filter for "Mine" view
    github_token: str = ""         # Optional read-only PAT (raises limit 60 -> 5000/hr)
    filter_mode: str = "all"       # "all" | "mine" | "open"
    poll_interval_sec: int = 300   # 5 min default (gentle on unauthenticated rate limit)
    sound_alert: bool = True
    global_registry_url: str = "https://raw.githubusercontent.com/CardputerZero/packages/main"
    cn_registry_url: str = "https://cardputer-zero-repo.oss-cn-shenzhen.aliyuncs.com/packages"
    etags: Dict[str, str] = field(default_factory=dict)

    def save(self) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
        os.replace(tmp, CONFIG_PATH)

    @classmethod
    def load(cls) -> "Config":
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
            valid = {k: v for k, v in raw.items() if k in cls.__dataclass_fields__}
            return cls(**valid)
        except Exception:
            return cls()
