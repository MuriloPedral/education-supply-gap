"""Carrega as escolas nacionais do manifesto do Censo Escolar em Parquet."""
import argparse
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import yaml
from filelock import FileLock

from src.ingestion.bronze_csv import convert, reusable
from src.ingestion.download import audit_hash, now, save_json, sha256
from src.utils.config import ROOT, data_path, load_settings

SOURCE = "censo_escolar_escolas"
REQUIRED = {
    "NU_ANO_CENSO", "CO_ENTIDADE", "CO_MUNICIPIO", "TP_SITUACAO_FUNCIONAMENTO",
    "TP_DEPENDENCIA", "TP_LOCALIZACAO", "IN_MED", "QT_MAT_MED", "QT_TUR_MED",
    "QT_MAT_MED_INT",
}


def source_csv(raw, cfg, year, entry):
    digest = audit_hash(cfg, year)
    archive = raw / str(year) / digest / f"{cfg['destino']}_{year}.zip"
    if (entry["fonte"] != SOURCE or entry["ano"] != year or not entry["lote"]
            or entry["status"] not in ("baixado", "reutilizado")
            or entry["arquivo"] != archive.relative_to(raw).as_posix()
            or entry["sha256"] != digest or not archive.resolve().is_relative_to(raw.resolve())
            or archive.stat().st_size != entry["bytes"] or sha256(archive) != digest):
        raise ValueError(f"ZIP ou manifesto inválido em {year}")
    item = entry["arquivos"]["escolas"]
    name = item["arquivo"]
    path = archive.parent / name
    if (not re.fullmatch(cfg["arquivo_regex"], name) or not path.stem.endswith(f"_{year}")
            or path.resolve().parent != archive.parent.resolve() or path.is_symlink()
            or path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]):
        raise ValueError(f"CSV de escolas inválido em {year}")
    return path


def load_year(raw, bronze, cfg, year, entry, previous, batch):
    path = source_csv(raw, cfg, year, entry)
    csv_hash = entry["arquivos"]["escolas"]["sha256"]
    folder = bronze / str(year)
    folder.mkdir(exist_ok=True)
    csv_path = path.relative_to(raw).as_posix()
    if previous and reusable(bronze, year, previous, csv_hash, entry["sha256"], csv_path,
                             SOURCE, f"{year}/{previous.get('lote')}.parquet"):
        return previous
    stamp = now()
    meta = {
        "_fonte": SOURCE, "_ano_arquivo": str(year), "_arquivo": csv_path,
        "_sha256_zip": entry["sha256"], "_sha256_csv": csv_hash, "_lote_raw": entry["lote"],
        "_lote": batch, "_ingerido_em": stamp,
    }
    destination = folder / f"{batch}.parquet"
    with TemporaryDirectory(dir=folder) as temp:
        output = Path(temp) / "escolas.parquet"
        required = REQUIRED | ({"QT_MAT_MED_CT", "QT_MAT_MED_PROP_3"} if year >= 2023 else set())
        rows, columns = convert(path, output, cfg, year, meta, required)
        digest = sha256(output)
        output.replace(destination)
    return dict(fonte=SOURCE, ano=year, lote=batch, lote_raw=entry["lote"], ingerido_em=stamp,
                arquivo=destination.relative_to(bronze).as_posix(), sha256=digest,
                sha256_csv=csv_hash, sha256_zip=entry["sha256"], linhas=rows,
                colunas_origem=columns, rejeitadas=0)


def ingest(raw, bronze, cfg, years):
    bronze.mkdir(parents=True, exist_ok=True)
    manifest = bronze / "_manifest.json"
    with FileLock(bronze / ".bronze.lock", timeout=600):
        entries = json.loads((raw / "_manifest.json").read_text(encoding="utf-8"))
        active = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        batch = uuid4().hex
        for year in years:
            key = str(year)
            result = load_year(raw, bronze, cfg, year, entries[key], active.get(key), batch)
            active[key] = result
            state = "validado" if result["lote"] == batch else "reutilizado"
            print(f"{year} | {state} | {result['linhas']} linhas | {result['colunas_origem']} campos",
                  flush=True)
        save_json(manifest, active)
    return active


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anos", nargs="+", type=int)
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "config/sources.yml").read_text(encoding="utf-8"))["sources"][SOURCE]
    years = list(dict.fromkeys(args.anos or cfg["anos"]))
    scope = load_settings()["scope"]
    for year in years:
        if year not in cfg["anos"] or not scope["ano_inicio"] <= year <= scope["ano_fim"]:
            parser.error(f"Edição fora do recorte: {year}")
    ingest(data_path("raw", cfg["destino"]), data_path("bronze", SOURCE), cfg, years)


if __name__ == "__main__":
    main()
