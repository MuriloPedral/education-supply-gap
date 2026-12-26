"""Reconciliar a Bronze Escolar e o lote do IBGE com a auditoria da RMC."""
import csv
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from caminhos import BASE, RAW, ROOT, ler_yaml

ANOS = {str(a) for a in range(2017, 2025)}


def ler(path):
    with path.open(encoding="utf-8-sig", newline="") as arquivo:
        return list(csv.DictReader(arquivo))


def por_ano(path):
    linhas = ler(path)
    dados = {r["ano"]: r for r in linhas}
    if set(dados) != ANOS or len(linhas) != len(ANOS):
        raise ValueError(f"Cobertura anual inválida em {path.name}")
    return dados


def manifesto(pasta):
    return json.loads((pasta / "_manifest.json").read_text(encoding="utf-8"))


def verificar(pasta, entrada):
    caminho = (pasta / entrada["arquivo"]).resolve()
    if not caminho.is_relative_to(pasta.resolve()):
        raise ValueError("Caminho fora do lote")
    with caminho.open("rb") as arquivo:
        if hashlib.file_digest(arquivo, "sha256").hexdigest() != entrada["sha256"]:
            raise ValueError(f"Hash divergente em {caminho.name}")
    return caminho


def conferir_ibge(cidades):
    lote = manifesto(RAW / "ibge")
    if lote["fonte"] != "ibge" or set(lote["arquivos"]) != {
        "municipios", "estimativas", "censo_demografico"
    }:
        raise ValueError("Fontes incompletas ou inesperadas no manifesto do IBGE")
    for entrada in lote["arquivos"].values():
        verificar(RAW / "ibge", entrada)
    linhas = ler(verificar(BASE.parent / "ibge", lote["cobertura"]))
    contagens = dict(linhas=len(linhas), totais=sum(r["populacao"] != "" for r in linhas),
                     jovens=sum(r["populacao_18_24"] != "" for r in linhas))
    if any(lote["cobertura"][k] != v for k, v in contagens.items()):
        raise ValueError("Contagens do manifesto IBGE divergentes da cobertura")
    chaves = {(r["ano"], r["co_municipio"]) for r in linhas}
    if len(linhas) != len(chaves) or chaves != {(a, c) for a in ANOS for c in cidades}:
        raise ValueError("Chaves municipais incompletas ou duplicadas no IBGE")
    referencia = por_ano(Path(__file__).with_name("populacao.csv"))
    for ano, ref in referencia.items():
        grupo = [r for r in linhas if r["ano"] == ano]
        for r in grupo:
            for campo, flag in (("populacao", "cobertura_total"), ("populacao_18_24", "cobertura_18_24")):
                if r[flag] != ("observado" if r[campo] else "ausente"):
                    raise ValueError(f"Cobertura de {campo} inconsistente em {ano}")
        for campo in ("populacao", "populacao_18_24"):
            esperado = ref[campo + "_rmc"]
            valores = [int(r[campo]) for r in grupo if r[campo] != ""]
            if esperado:
                if len(valores) != 29 or sum(valores) != int(esperado):
                    raise ValueError(f"Divergência em {campo}, {ano}")
            elif valores:
                raise ValueError(f"Lacuna preenchida em {campo}, {ano}")
    print("IBGE |", lote["lote"], "|", len(linhas), "pares município × ano conferidos")


def conferir_escolar(cidades):
    cfg = ler_yaml("sources.yml")["sources"]["censo_escolar_escolas"]
    raw = RAW / cfg["destino"]
    bronze = ROOT / ler_yaml("settings.yml")["paths"]["bronze"] / "censo_escolar_escolas"
    entradas, saidas = manifesto(raw), manifesto(bronze)
    campos = ["CO_MUNICIPIO", "IN_MED", "QT_MAT_MED", "QT_TUR_MED",
              "QT_MAT_MED_INT", "TP_SITUACAO_FUNCIONAMENTO"]
    for ano, ref in por_ano(BASE / "escolar.csv").items():
        origem, destino = entradas[ano], saidas[ano]
        if origem["sha256"] != ref["sha256"] or destino["sha256_zip"] != ref["sha256"]:
            raise ValueError(f"Edições divergentes em {ano}")
        arquivo = origem["arquivos"]["escolas"]
        pasta = verificar(raw, origem).parent
        if destino["sha256_csv"] != arquivo["sha256"]:
            raise ValueError(f"CSV divergente em {ano}")
        with verificar(pasta, arquivo).open(encoding=cfg["encoding"], newline="") as f:
            leitor = csv.reader(f, delimiter=cfg["sep"], strict=True)
            cabecalho = next(leitor)
            total = sum(1 for _ in leitor)
        with pq.ParquetFile(verificar(bronze, destino)) as parquet:
            if (parquet.schema_arrow.names[:len(cabecalho)] != cabecalho
                    or destino["colunas_origem"] != len(cabecalho) or destino["rejeitadas"] != 0
                    or parquet.metadata.num_rows != total or total != destino["linhas"]):
                raise ValueError(f"CSV nacional e Parquet divergentes em {ano}")
            colunas = campos + (["QT_MAT_MED_CT"] if int(ano) >= 2023 else [])
            tabela = parquet.read(columns=colunas)
            mascara = pc.is_in(tabela["CO_MUNICIPIO"], value_set=pa.array(sorted(cidades)))
            regiao = tabela.filter(mascara).to_pylist()
        medio = [r for r in regiao if r["IN_MED"] == "1"]
        resultado = dict(escolas_rmc=len(regiao), escolas_em=len(medio),
                         municipios_em=len({r["CO_MUNICIPIO"] for r in medio}),
                         matriculas=sum(int(r["QT_MAT_MED"]) for r in medio),
                         turmas=sum(int(r["QT_TUR_MED"]) for r in medio),
                         integral=sum(int(r["QT_MAT_MED_INT"]) for r in medio),
                         ativas_total_ausente=sum(r["TP_SITUACAO_FUNCIONAMENTO"] == "1"
                                                  and r["QT_MAT_MED"] == "" for r in regiao))
        if int(ano) >= 2023:
            resultado["tecnico"] = sum(int(r["QT_MAT_MED_CT"]) for r in medio)
        for campo, valor in resultado.items():
            if valor != int(ref[campo]):
                raise ValueError(f"Divergência em {ano}, {campo}")
        print(ano, "|", total, "linhas nacionais |", resultado["matriculas"], "matrículas na RMC")


if __name__ == "__main__":
    municipios = {r["co_municipio"] for r in ler(ROOT / ler_yaml("settings.yml")["scope"]["municipios_arquivo"])}
    if len(municipios) != 29:
        raise ValueError("Esperados 29 municípios")
    conferir_ibge(municipios)
    conferir_escolar(municipios)
