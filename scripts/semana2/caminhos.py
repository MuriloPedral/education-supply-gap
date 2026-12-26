import json
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LOCAL = Path(os.environ.get("RADAR_ZIPS", ROOT / "data/raw/semana2")).resolve()
BASE = ROOT / "data/auditoria/semana2"
BASE.mkdir(parents=True, exist_ok=True)


def ler_yaml(nome):
    return yaml.safe_load((ROOT / "config" / nome).read_text(encoding="utf-8-sig"))


RAW = ROOT / ler_yaml("settings.yml")["paths"]["raw"]
FONTES = ler_yaml("sources.yml")["sources"]


def localizar_zip(nome):
    """Respeita RADAR_ZIPS explícito. Sem a variável, prioriza a edição do manifesto."""
    legado = LOCAL / nome
    if os.environ.get("RADAR_ZIPS"):
        return legado
    for fonte, cfg in FONTES.items():
        for ano in cfg["anos"]:
            alias = cfg["zip_2024"] if ano == 2024 else f"{cfg['prefixo_auditoria']}_{ano}.zip"
            if nome != alias:
                continue
            pasta = RAW / cfg["destino"]
            manifesto = pasta / "_manifest.json"
            if not manifesto.exists():
                return legado
            entradas = json.loads(manifesto.read_text(encoding="utf-8"))
            if str(ano) not in entradas:
                return legado
            item = entradas[str(ano)]
            caminho = (pasta / item["arquivo"]).resolve()
            if (item["fonte"] != fonte or item["ano"] != ano
                    or not caminho.is_relative_to(pasta.resolve() / str(ano))
                    or caminho.suffix.lower() != ".zip"):
                raise ValueError(f"Entrada incompatível no manifesto de {nome}")
            if not caminho.is_file():
                raise FileNotFoundError(f"ZIP registrado no manifesto está ausente: {caminho}")
            return caminho
    raise ValueError(f"ZIP sem referência no catálogo: {nome}")
