"""Conciliação local dos anexos municipais do Inep, somente biblioteca padrão."""
import csv
import html
import io
import re
import sys
from collections import Counter
from zipfile import ZipFile

from caminhos import BASE, ROOT, localizar_zip
with (ROOT / "config/municipios_rmc.csv").open(encoding="utf-8-sig") as ref:
    RMC = {row["co_municipio"] for row in csv.DictReader(ref)}
if len(RMC) != 29:
    raise ValueError("Referência territorial inconsistente")
FIELDS = {"MATT": "QT_MAT", "INGR": "QT_ING", "CONCLT": "QT_CONC",
          "VAGT": "QT_VG_TOTAL", "INSCRT": "QT_INSCRITO_TOTAL"}
MODES = {"1": "Presencial", "2": "EaD"}


def metrics(mode):
    return list(FIELDS)[:3 if mode == "2" else 5]


def code(s):
    return html.unescape(s).strip().strip('"').strip()


def input_rows(z, pattern):
    name, = [n for n in z.namelist() if re.search(pattern, n, re.I)]
    with io.TextIOWrapper(z.open(name), encoding="latin1", newline="") as f:
        yield from csv.reader(f, delimiter=";")


def census(year):
    data = {m: {} for m in MODES}
    counts = {m: Counter() for m in MODES}
    profiles = {m: Counter() for m in MODES}
    head_office, seen = {}, set()
    with ZipFile(localizar_zip("superior.zip" if year == 2024 else f"superior_{year}.zip")) as z:
        rows = input_rows(z, rf"_IES_{year}\.CSV$")
        hdr = next(rows)
        for row in rows:
            k, name, loc = [row[hdr.index(c)].strip() for c in ("CO_IES", "NO_IES", "CO_MUNICIPIO_IES")]
            if k in head_office or not name or row[0] != str(year):
                raise ValueError(f"Cadastro IES inconsistente {k}")
            head_office[k] = loc
        rows = input_rows(z, rf"CADASTRO_CURSOS_{year}\.CSV$")
        hdr = next(rows)
        i = {v: j for j, v in enumerate(hdr)}
        cine = "CO_CINE_ROTULO2" if year == 2020 else "CO_CINE_ROTULO"
        for row in rows:
            if len(row) != len(hdr):
                raise ValueError(f"Linha CSV inadequada em {year}")
            city = row[i["CO_MUNICIPIO"]]
            if city not in RMC or row[i["TP_NIVEL_ACADEMICO"]] != "1":
                continue
            mode = row[i["TP_MODALIDADE_ENSINO"]]
            if row[i["NU_ANO_CENSO"]] != str(year) or row[i["TP_DIMENSAO"]] != mode or mode not in MODES:
                raise ValueError(f"Recorte inesperado {year}, {city}")
            ies, course, label = row[i["CO_IES"]], row[i["CO_CURSO"]], code(row[i[cine]])
            key = (mode, city, ies, course)
            if not (ies and course and label) or key in seen:
                raise ValueError(f"Chave ausente ou duplicada {key}")
            seen.add(key)
            totals = data[mode].setdefault((city, label), Counter())
            for metric in metrics(mode):
                totals[metric] += int(row[i[FIELDS[metric]]])
            mat = int(row[i["QT_MAT"]])
            counts[mode][ies] += mat
            p = profiles[mode]
            p["mat_rede_" + row[i["TP_REDE"]]] += mat
            degree = row[i["TP_GRAU_ACADEMICO"]]
            p["mat_grau_" + degree if degree else "mat_sem_grau"] += mat
            for field, idx in i.items():
                if field.startswith("QT_") and row[idx].isdigit():
                    p[field] += int(row[idx])
            if mode == "1":
                for kind in ("NOVA", "REMANESC"):
                    num, den = int(row[i["QT_ING_VG_"+kind]]), int(row[i["QT_VG_"+kind]])
                    p["excesso_"+kind] += int(num>den)
                    p["zero_"+kind] += int(num>0 and den==0)
    verify(year, counts, head_office, profiles)
    return data


def write_csv(filename, rows):
    with (BASE / filename).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def verify(year, counts, offices, profiles):
    rows = []
    all_counts = counts["1"].copy()
    all_counts.update(counts["2"])
    if any(not re.fullmatch(r"\d{7}", offices[k]) for k in all_counts):
        raise ValueError("Sede de IES não identificada")
    other = BASE / f"superior_resumo_{year}.csv"
    checks = {}
    if other.exists():
        with other.open(encoding="utf-8-sig") as f:
            checks = {r["modalidade"]: r for r in csv.DictReader(f)}
    for mode, name, raw in [("0","Total", all_counts)] + [(k, MODES[k], counts[k]) for k in MODES]:
        size = sum(raw.values())
        ordered = sorted((n for n in raw.values() if n > 0), reverse=True)
        rows.append(dict(modalidade=name, ies_com_linha=len(raw), ies_positivas=len(ordered),
                         matriculas=size, top4=sum(ordered[:4]), top10=sum(ordered[:10]),
                         empate_10_11=ordered[9] == ordered[10],
                         hhi=round(sum(n*n for n in ordered)*10000/size**2, 4),
                         matriculas_sede_fora=sum(v for k,v in raw.items() if offices[k] not in RMC)))
        r = rows[-1]
        r["ies_ambas"] = len(counts["1"] & counts["2"]) if mode == "0" else ""
        values = dict(QT_MAT=size, ies_ativas=len(ordered), ies_total=len(raw),
                      cr4=100*r["top4"]/size, cr10=100*r["top10"]/size, hhi=r["hhi"])
        if mode == "0":
            values["ies_ambas"] = r["ies_ambas"]
        else:
            p = profiles[mode]
            values.update({k: p[k] for k in checks.get(name, {}) if
                           k.startswith(("QT_", "mat_", "excesso_", "zero_")) and checks[name][k]})
            values.update(pct_sede_externa=100*r["matriculas_sede_fora"]/size,
                          pct_fem=100*p["QT_MAT_FEM"]/size,
                          pct_18_24=100*p["QT_ING_18_24"]/p["QT_ING"],
                          pct_em_publica=100*p["QT_ING_PROCESCPUBLICA"]/p["QT_ING"])
            if mode == "1":
                for kind in ("NOVA", "REMANESC"):
                    values["ing_100_"+kind] = 100*p["QT_ING_VG_"+kind]/p["QT_VG_"+kind]
                for kind in ("TOTAL","TOTAL_DIURNO","TOTAL_NOTURNO","NOVA"):
                    n = p["QT_INSC_VG_NOVA"] if kind == "NOVA" else p["QT_INSCRITO_"+kind]
                    values["inscr_vaga_"+kind] = n/p["QT_VG_"+kind]
        r["testes"] = len(values) if checks else 0
        r["diferencas"] = " ".join(k for k, v in values.items() if
                                     abs(float(checks[name][k])-v)>0.000051) if checks else "pendente"
    write_csv(f"sinopse_revisao_A_{year}.csv", rows)


def ods_rows(s):
    rest = b""
    while block := s.read(1024*1024):
        *rows, rest = (rest + block).split(b"</table:table-row>")
        yield from rows


def cells(row):
    result = []
    for part in row.split(b"<table:table-cell ")[1:]:
        repeat = re.search(rb'table:number-columns-repeated="(\d+)"', part)
        item = re.search(rb'office:value="([^"]+)"', part) or re.search(rb"<text:p>([^<]+)", part)
        value = code(item[1].decode()) if item else ""
        result.extend([value] * (int(repeat[1]) if repeat else 1))
    return result


def synopsis(z, mode):
    table = int(mode) + 1
    name, = [n for n in z.namelist() if re.search(rf"8[._]{table}.*\.ods$", n, re.I)]
    data, header = {}, []
    city_pattern = re.compile(rb"\b41\d{5}\b")
    with ZipFile(io.BytesIO(z.read(name))) as ods, ods.open("content.xml") as stream:
        for row in ods_rows(stream):
            if b"CO_MUNICIPIO" in row and b"CINE" in row:
                header = cells(row)
                city_col = header.index("CO_MUNICIPIO")
                cine_col = header.index("CO_CINE_ROTULO")
                indices = {m: header.index(m) for m in metrics(mode)}
                continue
            if not header or not city_pattern.search(row[:2400]):
                continue
            values = cells(row)
            if values[city_col] not in RMC:
                continue
            key = values[city_col], values[cine_col]
            if not key[1] or key in data:
                raise ValueError(f"Chave da Sinopse ausente ou repetida {key}")
            data[key] = {m: int(values[pos]) for m,pos in indices.items()}
    if not data:
        raise ValueError(f"Anexo sem dados em {name}")
    return data


def municipal(data):
    out = {}
    for (city, _), values in data.items():
        out.setdefault(city, Counter()).update(values)
    return out


def compare(year):
    src = census(year)
    summary = []
    with ZipFile(localizar_zip("sinopse_ok.zip" if year == 2024 else f"sinopse_{year}.zip")) as z:
        for mode, name in MODES.items():
            ref = synopsis(z, mode)
            for level, a, b in [("municipio", municipal(src[mode]), municipal(ref)),
                                ("municipio_cine", src[mode], ref)]:
                for m in metrics(mode):
                    common = a.keys() & b.keys()
                    mismatch = sum(a[k][m] != b[k][m] for k in common)
                    summary.append(dict(ano=year, modalidade=name, nivel=level, metrica=m,
                                        comuns=len(common), so_censo=len(a.keys()-b.keys()),
                                        so_sinopse=len(b.keys()-a.keys()), divergentes=mismatch,
                                        censo=sum(v[m] for v in a.values()),
                                        sinopse=sum(v[m] for v in b.values())))
    write_csv(f"sinopse_{year}.csv", summary)
    print(year, [r for r in summary if r["divergentes"] or r["so_censo"] or r["so_sinopse"]] or "Sem divergências")


if __name__ == "__main__":
    for year in (map(int, sys.argv[1:]) if sys.argv[1:] else range(2017, 2025)):
        compare(year)
