"""Ingestão independente do IBGE. Execute com python -m src.ingestion.ibge_sidra."""

import argparse
import csv
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from uuid import uuid4

import yaml
from filelock import FileLock

from src.ingestion.download import download_file, now, save_json, sha256
from src.utils.config import ROOT, data_path, load_settings

YEARS = tuple(range(2017, 2025))
ESTIMATES = (2017, 2018, 2019, 2020, 2021, 2024)
AGES = tuple(map(str, range(6575, 6582)))
CENSUS_TOTAL = "100362"
UFS = set("11 12 13 14 15 16 17 21 22 23 24 25 26 27 28 29 31 32 33 35 41 42 43 50 51 52 53".split())


def municipalities():
    path = ROOT / load_settings()["scope"]["municipios_arquivo"]
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    names = {r["co_municipio"]: r["no_municipio"] for r in rows}
    if len(rows) != 29 or len(names) != 29 or not all(re.fullmatch(r"41[0-9]{5}", m) for m in names):
        raise ValueError("Referência da RMC inválida")
    return names


def urls(names):
    refs = yaml.safe_load((ROOT / "config/sources.yml").read_text(encoding="utf-8"))["referencias"]
    result = {"municipios": refs["municipios_br"]}
    for key, table, variable, years in (
        ("estimativas", 6579, 9324, ESTIMATES), ("censo_demografico", 9514, 93, (2022,))
    ):
        cfg = refs[key]
        if (cfg["tabela"], cfg["variavel"], tuple(cfg["anos"])) != (table, variable, years):
            raise ValueError(f"Conferir contrato do IBGE para {key}")
        params = {"localidades": "N6[" + ",".join(sorted(names)) + "]"}
        if "classificacao" in cfg:
            params["classificacao"] = cfg["classificacao"]
        base = cfg["metadados"].removesuffix("/metadados")
        periods = "|".join(map(str, years))
        result[key] = f"{base}/periodos/{periods}/variaveis/{variable}?{urlencode(params)}"
    return result


def observations(payload, names, census):
    data, = payload
    variable, years, ages = ("93", (2022,), (CENSUS_TOTAL, *AGES)) if census else ("9324", ESTIMATES, ("total",))
    if str(data["id"]) != variable or data.get("unidade") != "Pessoas":
        raise ValueError("Variável ou unidade incorreta")
    values = {}
    for group in data["resultados"]:
        categories = {}
        for category in group["classificacoes"]:
            key = str(category["id"])
            if key in categories:
                raise ValueError("Classificação duplicada")
            code, = category["categoria"]
            categories[key] = code
        age = categories.get("287", "total")
        expected = {"2": "6794", "287": age, "286": "113635"} if census else {}
        if categories != expected:
            raise ValueError("Recorte populacional incompatível")
        for series in group["series"]:
            if series["localidade"].get("nivel", {}).get("id") != "N6":
                raise ValueError("Nível territorial diferente de município")
            place = str(series["localidade"]["id"])
            for year, value in series["serie"].items():
                key = (place, year, age)
                if key in values or not re.fullmatch(r"[0-9]+", str(value)):
                    raise ValueError(f"Observação inválida ou duplicada em {key}")
                values[key] = int(value)
    if set(values) != {(m, str(y), age) for m in names for y in years for age in ages}:
        raise ValueError(f"Cobertura incompatível na variável {variable}")
    return values


def coverage(raw, names):
    places = raw["municipios"]
    official = {str(m["municipio-id"]): m["municipio-nome"] for m in places}
    if (len(official) != len(places) or not names.items() <= official.items()
            or {m[:2] for m in official} != UFS or not all(re.fullmatch(r"[0-9]{7}", m) for m in official)):
        raise ValueError("Cadastro nacional incompleto, duplicado ou divergente da RMC")
    estimates = observations(raw["estimativas"], names, False)
    census = observations(raw["censo_demografico"], names, True)
    rows = []
    for year in YEARS:
        for city in sorted(names):
            young = None
            if year == 2022:
                table, method = 9514, "censo"
                total = census[city, "2022", CENSUS_TOTAL]
                young = sum(census[city, "2022", age] for age in AGES)
                if not 0 < young <= total:
                    raise ValueError(f"Faixa de 18 a 24 anos inválida em {city}")
            elif year in ESTIMATES:
                table, method = 6579, "estimativa"
                total = estimates[city, str(year), "total"]
            else:
                table = method = total = None
            if total is not None and total <= 0:
                raise ValueError(f"Total populacional inválido em {city}, {year}")
            rows.append(dict(ano=year, co_municipio=city, tabela=table, metodo=method,
                             ano_referencia=year if table else None, populacao=total,
                             populacao_18_24=young,
                             cobertura_total="observado" if table else "ausente",
                             cobertura_18_24="observado" if young is not None else "ausente"))
    return rows


def ingest(root: Path, audit: Path, force=False):
    names = municipalities()
    sources = urls(names)
    root.mkdir(parents=True, exist_ok=True)
    audit.mkdir(parents=True, exist_ok=True)
    manifest = root / "_manifest.json"
    with FileLock(root / ".sidra.lock", timeout=600):
        cached = manifest.is_file() and not force
        previous = json.loads(manifest.read_text(encoding="utf-8")) if cached else None
        batch = previous["lote"] if cached else uuid4().hex
        if not re.fullmatch("[0-9a-f]{32}", batch):
            raise ValueError("Lote inválido")
        folder = root / batch
        report = audit / f"{batch}.csv"
        with TemporaryDirectory(dir=root) as temp:
            staged = Path(temp)
            files, raw = {}, {}
            for key, url in sources.items():
                path = (folder if cached else staged) / f"{key}.json"
                if not cached:
                    download_file(url, path)
                files[key] = dict(arquivo=f"{batch}/{path.name}", url=url,
                                  sha256=sha256(path), bytes=path.stat().st_size)
                if cached and files[key] != previous["arquivos"][key]:
                    raise ValueError(f"Cache ou URL de {key} divergente. Verifique antes de usar --force.")
                raw[key] = json.loads(path.read_bytes())
            rows = coverage(raw, names)
            with (staged / "cobertura.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            summary = dict(arquivo=report.name, sha256=sha256(staged / "cobertura.csv"), linhas=len(rows),
                           totais=sum(r["populacao"] is not None for r in rows),
                           jovens=sum(r["populacao_18_24"] is not None for r in rows))
            if cached and (summary != previous["cobertura"] or previous["fonte"] != "ibge"
                           or set(files) != set(previous["arquivos"])):
                raise ValueError("Dados recalculados divergem do manifesto")
            if not cached:
                folder.mkdir()
                for key in sources:
                    (staged / f"{key}.json").replace(folder / f"{key}.json")
            (staged / "cobertura.csv").replace(report)
            if cached:
                return "reutilizado", previous
            event = dict(fonte="ibge", lote=batch, baixado_em=now(), arquivos=files, cobertura=summary)
            save_json(folder / "_manifest.json", event)
            save_json(manifest, event)
            return "baixado", event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="Consultar novamente e gerar outro lote")
    args = parser.parse_args()
    audit = ROOT / "data/auditoria/ibge"
    status, event = ingest(data_path("raw", "ibge"), audit, args.force)
    print(status, event["lote"], event["cobertura"])


if __name__ == "__main__":
    main()
