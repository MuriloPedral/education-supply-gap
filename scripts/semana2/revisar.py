"""Recontagem independente por CSV, sem pandas. Executar após escolar.py e superior.py."""
import csv
import io
import math
import sys
import zipfile
from collections import Counter, defaultdict

from caminhos import BASE, ROOT, localizar_zip


def ler(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


RMC = {r["co_municipio"] for r in ler(ROOT / "config/municipios_rmc.csv")}
BASE_QT = ("QT_MAT QT_ING QT_CONC QT_MAT_FEM QT_MAT_MASC QT_ING_0_17 QT_ING_18_24 "
           "QT_ING_25_29 QT_ING_30_34 QT_ING_35_39 QT_ING_40_49 QT_ING_50_59 QT_ING_60_MAIS "
           "QT_ING_PROCESCPUBLICA QT_ING_PROCESCPRIVADA QT_ING_PROCNAOINFORMADA").split()
PRESENCIAL_QT = ("QT_VG_TOTAL QT_VG_TOTAL_DIURNO QT_VG_TOTAL_NOTURNO QT_VG_NOVA QT_VG_REMANESC "
                 "QT_VG_PROG_ESPECIAL QT_INSCRITO_TOTAL QT_INSCRITO_TOTAL_DIURNO QT_INSCRITO_TOTAL_NOTURNO "
                 "QT_INSC_VG_NOVA QT_ING_VG_NOVA QT_ING_VG_REMANESC QT_ING_VG_PROG_ESPECIAL "
                 "QT_ING_OUTRA_FORMA QT_MAT_DIURNO QT_MAT_NOTURNO").split()
if len(RMC) != 29:
    raise ValueError("Referência territorial incorreta")


def arquivo(fonte, ano):
    nome = ("sinopse_ok" if fonte == "sinopse" else fonte) if ano == 2024 else f"{fonte}_{ano}"
    return localizar_zip(nome + ".zip")


def registros(fonte, ano, marcador):
    with zipfile.ZipFile(arquivo(fonte, ano)) as z:
        nome, = [n for n in z.namelist() if marcador in n.lower() and n.lower().endswith(".csv")]
        with io.TextIOWrapper(z.open(nome), encoding="latin1", newline="") as f:
            linhas = csv.reader(f, delimiter=";")
            header = next(linhas)
            idx = header.index("CO_MUNICIPIO")
            for row in linhas:
                if not row or row[idx] not in RMC:
                    continue
                if len(row) != len(header):
                    raise ValueError((ano, fonte, "largura inválida", linhas.line_num))
                d = dict(zip(header, row))
                if d["NU_ANO_CENSO"] != str(ano):
                    raise ValueError("Ano divergente")
                yield d


def escolar(ano):
    ref, = [r for r in ler(BASE/"escolar.csv") if r["ano"] == str(ano)]
    valores = Counter()
    for r in registros("escolar", ano, "microdados_ed_basica"):
        valores["escolas_rmc"] += 1
        valores["ativas_total_ausente"] += int(not r["QT_MAT_MED"] and r["TP_SITUACAO_FUNCIONAMENTO"] == "1")
        if not r["QT_MAT_MED"] or int(r["QT_MAT_MED"]) == 0:
            continue
        n = int(r["QT_MAT_MED"])
        valores["escolas_em"] += 1
        valores["matriculas"] += n
        valores["privadas" if r["TP_DEPENDENCIA"] == "4" else "publicas"] += n
        valores["rurais"] += n if r["TP_LOCALIZACAO"] == "2" else 0
        for k, campo in [("integral","QT_MAT_MED_INT"), ("turmas","QT_TUR_MED"), ("tecnico","QT_MAT_MED_CT")]:
            if campo in r:
                valores[k] += int(r[campo])
    return comparar(ref, valores)


def comparar(ref, calc):
    erros = [f"{k}={v} vs {ref.get(k)}" for k,v in calc.items()
             if not ref.get(k) or not math.isclose(float(ref[k]),v,abs_tol=0.000051)]
    return len(calc), erros


def superior(ano):
    ref = {r["modalidade"]: r for r in ler(BASE/f"superior_resumo_{ano}.csv")}
    acumulado = defaultdict(Counter)
    ies = defaultdict(Counter)
    for r in registros("superior", ano, "cadastro_cursos"):
        if r["TP_NIVEL_ACADEMICO"] != "1":
            continue
        mod = {"1":"Presencial", "2":"EaD"}[r["TP_MODALIDADE_ENSINO"]]
        if r["TP_DIMENSAO"] != r["TP_MODALIDADE_ENSINO"]:
            raise ValueError("Dimensão municipal inconsistente")
        v = acumulado[mod]
        for k in BASE_QT + (PRESENCIAL_QT if mod == "Presencial" else []):
            v[k] += int(r[k])
        if mod == "Presencial":
            for tipo in ("NOVA","REMANESC"):
                n, d = int(r["QT_ING_VG_"+tipo]), int(r["QT_VG_"+tipo])
                v["zero_"+tipo] += int(n > 0 and d == 0)
                v["excesso_"+tipo] += int(n > d)
        mat = int(r["QT_MAT"])
        v["mat_rede_" + r["TP_REDE"]] += mat
        grau = r["TP_GRAU_ACADEMICO"]
        campo = "mat_grau_" + grau if grau in {"0","1","2","3","4"} else ("mat_grau_outro" if grau else "mat_sem_grau")
        v[campo] += mat
        for chave in (mod, "Total"):
            ies[chave][r["CO_IES"]] += mat
    for mod in ("Presencial","EaD","Total"):
        valores = sorted(ies[mod].values(), reverse=True)
        m = sum(valores)
        acumulado[mod].update(dict(ies_ativas=sum(n>0 for n in valores),ies_total=len(valores),
                                   cr4=100*sum(valores[:4])/m,cr10=100*sum(valores[:10])/m,
                                   hhi=10000*sum(n*n for n in valores)/(m*m)))
    acumulado["Total"]["QT_MAT"] = sum(ies["Total"].values())
    for mod, v in acumulado.items():
        if mod != "Total":
            v["pct_18_24"] = v["QT_ING_18_24"]*100/v["QT_ING"]
            v["pct_em_publica"] = v["QT_ING_PROCESCPUBLICA"]*100/v["QT_ING"]
            v["pct_fem"] = v["QT_MAT_FEM"]*100/v["QT_MAT"]
    vals = acumulado["Presencial"]
    for k, num, den, factor in [
        ("ing_100_NOVA","QT_ING_VG_NOVA","QT_VG_NOVA",100),
        ("ing_100_REMANESC","QT_ING_VG_REMANESC","QT_VG_REMANESC",100),
        ("inscr_vaga_NOVA","QT_INSC_VG_NOVA","QT_VG_NOVA",1),
        *[("inscr_vaga_"+s,"QT_INSCRITO_"+s,"QT_VG_"+s,1) for s in ("TOTAL","TOTAL_DIURNO","TOTAL_NOTURNO")]]:
        if vals[den] <= 0:
            raise ValueError(f"Indicador indisponível {ano} {k}")
        vals[k] = factor*vals[num]/vals[den]
    checks = [comparar(ref[k],v) for k,v in acumulado.items()]
    return sum(q for q,_ in checks), [e for _,erros in checks for e in erros]


if __name__ == "__main__":
    falhas = []
    for ano in (map(int,sys.argv[1:]) if sys.argv[1:] else range(2017,2025)):
        for func in [escolar, superior]:
            total, erros = func(ano)
            falhas.extend(erros)
            print(ano, func.__name__, total, erros or "OK", flush=True)
    if falhas:
        raise SystemExit("Há divergências na segunda contagem.")
