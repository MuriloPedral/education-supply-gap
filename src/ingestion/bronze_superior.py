"""Ingestão nacional de cursos e IES com publicação conjunta por manifesto."""

import argparse
import hashlib
import json
import re
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

import yaml
from filelock import FileLock

from src.ingestion.bronze_csv import convert, reusable
from src.ingestion.download import audit_hash, now, save_json, sha256
from src.utils.config import ROOT, data_path, load_settings

SOURCE = "censo_superior"
PATTERNS = {"cursos": "arquivo_regex", "ies": "ies_regex"}
REQUIRED = {
    "cursos": {"NU_ANO_CENSO", "CO_IES", "CO_CURSO", "CO_MUNICIPIO", "TP_DIMENSAO",
               "TP_MODALIDADE_ENSINO", "TP_NIVEL_ACADEMICO", "QT_MAT", "QT_ING",
               "QT_CONC", "QT_VG_TOTAL", "NO_CINE_ROTULO"},
    "ies": {"NU_ANO_CENSO", "CO_IES", "NO_IES", "CO_MUNICIPIO_IES"},
}


def source_files(raw, cfg, year, entry):
    """Confere o ZIP auditado e a identidade de ambos os CSVs antes de gravar."""
    digest = audit_hash(cfg, year)
    archive = raw / str(year) / digest / f"{cfg['destino']}_{year}.zip"
    if (entry["fonte"] != SOURCE or entry["ano"] != year or not entry["lote"]
            or entry["status"] not in ("baixado", "reutilizado")
            or entry["arquivo"] != archive.relative_to(raw).as_posix()
            or entry["sha256"] != digest or archive.is_symlink()
            or not archive.resolve().is_relative_to(raw.resolve())
            or archive.stat().st_size != entry["bytes"] or sha256(archive) != digest
            or set(entry["arquivos"]) != set(PATTERNS)):
        raise ValueError(f"ZIP ou manifesto inválido em {year}")
    files = {}
    with ZipFile(archive) as z:
        for role, pattern in PATTERNS.items():
            item = entry["arquivos"][role]
            name = item["arquivo"]
            path = archive.parent / name
            if (not re.fullmatch(cfg[pattern], name) or not path.stem.endswith(f"_{year}")
                    or PureWindowsPath(item["membro"]).name != name
                    or path.is_symlink() or path.resolve().parent != archive.parent.resolve()
                    or path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]):
                raise ValueError(f"CSV de {role} inválido em {year}")
            with z.open(item["membro"]) as member:
                if hashlib.file_digest(member, "sha256").hexdigest() != item["sha256"]:
                    raise ValueError(f"CSV de {role} diverge do ZIP de {year}")
            files[role] = path
    return files


def load_pair(raw, bronze, cfg, year, entry, previous, batch):
    files = source_files(raw, cfg, year, entry)
    paths = {role: path.relative_to(raw).as_posix() for role, path in files.items()}
    old_batch = previous.get("cursos", {}).get("lote")
    if (set(previous) == set(PATTERNS)
            and previous["ies"].get("lote") == old_batch
            and previous["ies"].get("lote_raw") == previous["cursos"].get("lote_raw")
            and all(reusable(bronze, year, previous[role], entry["arquivos"][role]["sha256"],
                             entry["sha256"], paths[role], SOURCE,
                             f"{year}/{old_batch}/{role}.parquet") for role in files)):
        return previous

    folder = bronze / str(year)
    folder.mkdir(exist_ok=True)
    if folder.resolve().parent != bronze.resolve():
        raise ValueError(f"Destino fora da Bronze em {year}")
    stamp = now()
    pair = {}
    with TemporaryDirectory(dir=folder) as temp:
        for role, path in files.items():
            csv_hash = entry["arquivos"][role]["sha256"]
            meta = dict(_fonte=SOURCE, _ano_arquivo=str(year), _arquivo=paths[role],
                        _sha256_zip=entry["sha256"], _sha256_csv=csv_hash,
                        _lote_raw=entry["lote"], _lote=batch, _ingerido_em=stamp)
            required = REQUIRED[role].copy()
            if role == "cursos":
                required.add("CO_CINE_ROTULO2" if year == 2020 else "CO_CINE_ROTULO")
            output = Path(temp) / f"{role}.parquet"
            rows, columns = convert(path, output, cfg, year, meta, required)
            pair[role] = dict(fonte=SOURCE, ano=year, lote=batch, lote_raw=entry["lote"],
                              ingerido_em=stamp, arquivo=f"{year}/{batch}/{output.name}",
                              sha256=sha256(output), sha256_zip=entry["sha256"],
                              sha256_csv=csv_hash, linhas=rows, colunas_origem=columns,
                              rejeitadas=0)
        # A pasta de versão só fica disponível quando os dois arquivos estão prontos.
        Path(temp).rename(folder / batch)
    return pair


def ingest(raw, bronze, cfg, years):
    bronze.mkdir(parents=True, exist_ok=True)
    manifest = bronze / "_manifest.json"
    with FileLock(bronze / ".bronze.lock", timeout=600):
        entries = json.loads((raw / "_manifest.json").read_text(encoding="utf-8"))
        active = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else {}
        batch = uuid4().hex
        for year in dict.fromkeys(years):
            key = str(year)
            if key not in entries:
                raise ValueError(f"Edição {year} ausente no manifesto RAW")
            pair = load_pair(raw, bronze, cfg, year, entries[key], active.get(key, {}), batch)
            active[key] = pair
            state = "validado" if pair["cursos"]["lote"] == batch else "reutilizado"
            print(f"{year} | {state} | cursos {pair['cursos']['linhas']} | ies {pair['ies']['linhas']}",
                  flush=True)
        # O ponteiro ativo muda uma única vez, após todas as edições solicitadas.
        save_json(manifest, active)
    return active


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anos", type=int, nargs="+")
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "config/sources.yml").read_text(encoding="utf-8"))["sources"][SOURCE]
    scope = load_settings()["scope"]
    years = args.anos or cfg["anos"]
    for year in years:
        if year not in cfg["anos"] or not scope["ano_inicio"] <= year <= scope["ano_fim"]:
            parser.error(f"Edição fora do recorte: {year}")
    ingest(data_path("raw", cfg["destino"]), data_path("bronze", SOURCE), cfg, years)


if __name__ == "__main__":
    main()
