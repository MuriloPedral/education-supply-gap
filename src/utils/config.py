from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[2]


def load_settings() -> dict:
    """Lê as configurações do projeto."""
    settings_path = ROOT / "config" / "settings.yml"
    with settings_path.open(encoding="utf-8") as settings_file:
        return yaml.safe_load(settings_file)


def data_path(layer: str, *parts: str) -> Path:
    """Retorna o caminho absoluto de uma camada ou de um arquivo nela."""
    settings = load_settings()
    return ROOT / settings["paths"][layer] / Path(*parts)