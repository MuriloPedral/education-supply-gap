"""Conversão e verificação de CSVs nacionais da Bronze do Inep."""

import csv
import re

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as arrow_csv
import pyarrow.parquet as pq

from src.ingestion.download import sha256

METADATA = ("_fonte", "_ano_arquivo", "_arquivo", "_sha256_zip", "_sha256_csv",
            "_lote_raw", "_lote", "_ingerido_em")


def convert(path, output, cfg, year, meta, required):
    with path.open(encoding=cfg["encoding"], newline="") as stream:
        names = next(csv.reader(stream, delimiter=cfg["sep"], strict=True), [])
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


def reusable(bronze, year, previous, csv_hash, zip_hash, csv_path, source, filename):
    """Só reutiliza o Parquet se os controles do manifesto também conferirem."""
    if not previous or not re.fullmatch("[0-9a-f]{32}", str(previous.get("lote"))):
        return False
    expected = dict(fonte=source, ano=year, sha256_zip=zip_hash, sha256_csv=csv_hash,
                    arquivo=filename, rejeitadas=0)
    if any(previous.get(key) != value for key, value in expected.items()):
        return False
    path = bronze / expected["arquivo"]
    if (not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(bronze.resolve())
            or sha256(path) != previous.get("sha256")):
        return False
    with pq.ParquetFile(path) as parquet:
        offset = parquet.metadata.num_columns - len(METADATA)
        if (parquet.metadata.num_rows != previous.get("linhas")
                or offset != previous.get("colunas_origem")
                or parquet.schema_arrow.names[offset:] != list(METADATA)):
            return False
        # Os campos técnicos são constantes por arquivo. Conferir pelo rodapé sem ler os dados.
        values = (source, str(year), csv_path, zip_hash, csv_hash, previous.get("lote_raw"),
                  previous["lote"], previous.get("ingerido_em"))
        for index in range(parquet.metadata.num_row_groups):
            group = parquet.metadata.row_group(index)
            for position, value in enumerate(values, offset):
                stats = group.column(position).statistics
                if not stats or stats.null_count or stats.min != value or stats.max != value:
                    return False
        return True
