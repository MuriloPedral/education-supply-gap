"""Carrega as escolas nacionais do manifesto do Censo Escolar em Parquet."""
import argparse
import csv
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as arrow_csv
import pyarrow.parquet as pq
import yaml
from filelock import FileLock

from src.ingestion.download import audit_hash, now, save_json, sha256
from src.utils.config import ROOT, data_path, load_settings

SOURCE = "censo_escolar_escolas"
METADATA = ("_fonte", "_ano_arquivo", "_arquivo", "_sha256_zip", "_sha256_csv",
            "_lote_raw", "_lote", "_ingerido_em")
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


def convert(path, output, cfg, year, meta):
    with path.open(encoding=cfg["encoding"], newline="") as stream:
        names = next(csv.reader(stream, delimiter=cfg["sep"], strict=True), [])
    required = REQUIRED | ({"QT_MAT_MED_CT", "QT_MAT_MED_PROP_3"} if year >= 2023 else set())
    if (len(set(names)) != len(names) or not required.issubset(names)
            or set(names).intersection(meta) or "" in names):
        raise ValueError(f"Cabeçalho inválido em {year}")
    schema = pa.schema([(name, pa.string()) for name in [*names, *meta]])
    rows = 0
    options = arrow_csv.ReadOptions(encoding=cfg["encoding"], block_size=8 * 1024**2)
    parse = arrow_csv.ParseOptions(delimiter=cfg["sep"], ignore_empty_lines=False,
                                   newlines_in_values=True)
    convert_options = arrow_csv.ConvertOptions(
        column_types={name: pa.string() for name in names}, strings_can_be_null=False)
    with arrow_csv.open_csv(path, read_options=options, parse_options=parse,
                            convert_options=convert_options) as reader, pq.ParquetWriter(
            output, schema, compression="zstd") as writer:
        if reader.schema.names != names:
            raise ValueError(f"Colunas divergentes em {year}")
        for batch in reader:
            if not pc.all(pc.equal(batch.column("NU_ANO_CENSO"), str(year))).as_py():
                raise ValueError(f"Ano divergente em {year}")
            extra = [pa.repeat(value, batch.num_rows) for value in meta.values()]
            writer.write_batch(pa.RecordBatch.from_arrays([*batch.columns, *extra], schema=schema))
            rows += batch.num_rows
    with pq.ParquetFile(output) as result:
        if not rows or result.metadata.num_rows != rows or result.schema_arrow != schema:
            raise ValueError(f"Falha de reconciliação em {year}")
    return rows, len(names)


def reusable(bronze, year, previous, csv_hash, zip_hash, csv_path):
    """Só reutiliza o Parquet se os controles do manifesto também conferirem."""
    if not previous or not re.fullmatch("[0-9a-f]{32}", str(previous.get("lote"))):
        return False
    expected = dict(fonte=SOURCE, ano=year, sha256_zip=zip_hash, sha256_csv=csv_hash,
                    arquivo=f"{year}/{previous['lote']}.parquet", rejeitadas=0)
    if any(previous.get(key) != value for key, value in expected.items()):
        return False
    path = bronze / expected["arquivo"]
    if not path.is_file() or path.is_symlink() or sha256(path) != previous.get("sha256"):
        return False
    with pq.ParquetFile(path) as parquet:
        offset = parquet.metadata.num_columns - len(METADATA)
        if (parquet.metadata.num_rows != previous.get("linhas")
                or offset != previous.get("colunas_origem")
                or parquet.schema_arrow.names[offset:] != list(METADATA)):
            return False
        # Os campos técnicos são constantes por arquivo. Conferir pelo rodapé sem ler as escolas.
        values = (SOURCE, str(year), csv_path, zip_hash, csv_hash, previous.get("lote_raw"),
                  previous["lote"], previous.get("ingerido_em"))
        for index in range(parquet.metadata.num_row_groups):
            group = parquet.metadata.row_group(index)
            for position, value in enumerate(values, offset):
                stats = group.column(position).statistics
                if not stats or stats.null_count or stats.min != value or stats.max != value:
                    return False
        return True


def load_year(raw, bronze, cfg, year, entry, previous, batch):
    path = source_csv(raw, cfg, year, entry)
    csv_hash = entry["arquivos"]["escolas"]["sha256"]
    folder = bronze / str(year)
    folder.mkdir(exist_ok=True)
    csv_path = path.relative_to(raw).as_posix()
    if reusable(bronze, year, previous, csv_hash, entry["sha256"], csv_path):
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
        rows, columns = convert(path, output, cfg, year, meta)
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
