"""Data loading. Resolution order for each file (first hit wins):

0. $BANWATCH_SUBSTANCES / $BANWATCH_HISTORY / $BANWATCH_LEAD_TIMES (explicit per-file path)
1. $BANWATCH_DATA_DIR/<file>
2. <repo>/data/<file>                    (after the data branches are merged)
3. `git show <branch>:data/<file>`        (live pick-up of the other agents' branches)
4. backend/fixtures/<file>                (clearly-marked fixtures)
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
FIXTURES = BACKEND_DIR / "fixtures"

BRANCH_FOR = {   # branches tried in order (agents sometimes commit to each other's branch)
    "substances.json": ["data-pipeline", "data-history", "main"],
    "history.json": ["data-history", "data-pipeline", "main"],
    "lead_times.json": ["data-history", "data-pipeline", "main"],
}


def _git_show(branch: str, path: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(REPO_DIR), "show", f"{branch}:{path}"],
                           capture_output=True, text=True, timeout=10)
        return r.stdout if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        return None


def load_json(name: str, use_git: bool = True) -> tuple[dict | None, str]:
    env_dir = os.environ.get("BANWATCH_DATA_DIR")
    per_file = os.environ.get("BANWATCH_" + name.split(".")[0].upper())   # e.g. BANWATCH_HISTORY=/path/history.json
    for p in ([Path(per_file)] if per_file else []) + ([Path(env_dir) / name] if env_dir else []) + [REPO_DIR / "data" / name]:
        if p.exists():
            try:
                return json.loads(p.read_text()), str(p)
            except json.JSONDecodeError:
                continue   # file mid-write by another agent: fall through
    if use_git and os.environ.get("BANWATCH_NO_GIT") != "1":
        for br in BRANCH_FOR[name]:
            txt = _git_show(br, f"data/{name}")
            if txt:
                try:
                    return json.loads(txt), f"git:{br}:data/{name}"
                except json.JSONDecodeError:
                    pass
    p = FIXTURES / name
    if p.exists():
        return json.loads(p.read_text()), f"fixture:{p.name}"
    return None, "missing"


@dataclass
class Store:
    substances: list[dict] = field(default_factory=list)
    history: list[dict] = field(default_factory=list)
    lead_times: dict | None = None
    sources: dict = field(default_factory=dict)
    generated_at: dict = field(default_factory=dict)

    @classmethod
    def load(cls) -> "Store":
        s = cls()
        subs, s.sources["substances"] = load_json("substances.json")
        hist, s.sources["history"] = load_json("history.json")
        lt, s.sources["lead_times"] = load_json("lead_times.json")
        s.substances = (subs or {}).get("substances", [])
        s.history = (hist or {}).get("events", [])
        s.lead_times = lt
        s.generated_at = {"substances": (subs or {}).get("generated_at"),
                          "history": (hist or {}).get("generated_at"),
                          "lead_times": (lt or {}).get("generated_at") if lt else None}
        return s

    @property
    def by_id(self) -> dict[str, dict]:
        return {x["id"]: x for x in self.substances}
