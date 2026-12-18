"""Consulta de conferência. Não grava dados e não substitui o conector Bronze."""
import csv
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from caminhos import ROOT
API = "https://servicodados.ibge.gov.br/api/"


def get(path):
    with urlopen(API + path, timeout=60) as response:
        return json.load(response)


def conferir(codigos, tabela, periodos, variavel, classificacao=None):
    params = {"localidades": "N6[" + ",".join(sorted(codigos)) + "]"}
    if classificacao:
        params["classificacao"] = classificacao
    url = f"v3/agregados/{tabela}/periodos/{'|'.join(periodos)}/variaveis/{variavel}?"
    dados, = get(url + urlencode(params))
    resultados = {}
    for grupo in dados["resultados"]:
        idade = next((next(iter(c["categoria"])) for c in grupo["classificacoes"]
                      if str(c["id"]) == "287"), "total")
        for serie in grupo["series"]:
            municipio = str(serie["localidade"]["id"])
            for ano, valor in serie["serie"].items():
                chave = (municipio, ano, idade)
                if chave in resultados or not str(valor).isdigit():
                    raise ValueError(f"Valor inválido ou duplicado em {chave}")
                resultados[chave] = int(valor)
    return resultados


def main():
    with (ROOT / "config/municipios_rmc.csv").open(encoding="utf-8-sig") as arq:
        linhas = list(csv.DictReader(arq))
    nomes = {r["co_municipio"]: r["no_municipio"] for r in linhas}
    pr = get("v1/localidades/estados/41/municipios")
    oficiais = {str(m["id"]): m["nome"] for m in pr}
    if len(linhas) != 29 or len(nomes) != 29 or not nomes.items() <= oficiais.items():
        raise ValueError("Divergência na referência local")
    anos = ["2017", "2018", "2019", "2020", "2021", "2024"]
    estimativas = conferir(nomes, 6579, anos, 9324)
    if set(estimativas) != {(m, a, "total") for m in nomes for a in anos}:
        raise ValueError("Cobertura inesperada das estimativas")
    idades = [str(i) for i in range(6575, 6582)]
    filtro = "2[6794]|287[100362," + ",".join(idades) + "]|286[113635]"
    censo = conferir(nomes, 9514, ["2022"], 93, filtro)
    if set(censo) != {(m, "2022", i) for m in nomes for i in ["100362"] + idades}:
        raise ValueError("Cobertura inesperada do Censo")
    for m in nomes:
        jovens = sum(censo[m, "2022", i] for i in idades)
        if not 0 < jovens <= censo[m, "2022", "100362"]:
            raise ValueError(f"Faixa inválida em {m}")
    print(len(nomes), "municípios,", len(estimativas), "estimativas,", len(censo), "valores censitários")


if __name__ == "__main__":
    main()
