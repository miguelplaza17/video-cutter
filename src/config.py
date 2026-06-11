import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_config(path: str | None = None) -> dict:
    _load_dotenv()
    cfg_path = Path(path) if path else ROOT / "config.yaml"
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    cfg["openrouter"]["api_key"] = os.environ.get("OPENROUTER_API_KEY", "")
    if not cfg["openrouter"]["api_key"]:
        raise SystemExit("Defina a variável de ambiente OPENROUTER_API_KEY")

    workdir = ROOT / cfg["paths"]["workdir"]
    workdir.mkdir(parents=True, exist_ok=True)
    cfg["paths"]["workdir_abs"] = workdir
    return cfg
