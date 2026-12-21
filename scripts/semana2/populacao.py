"""Cobertura dos denominadores do IBGE na RMC, por ano de referência."""
import csv
from caminhos import BASE, ROOT
from validar_ibge import conferir, get


def main():
    with (ROOT/"config/municipios_rmc.csv").open(encoding="utf-8-sig") as f:
        nomes = {r["co_municipio"]:r["no_municipio"] for r in csv.DictReader(f)}
    oficiais = {str(m["id"]): m["nome"] for m in get("v1/localidades/estados/41/municipios")}
    if len(nomes) != 29 or not nomes.items() <= oficiais.items():
        raise ValueError("Referência municipal inválida")
    anos = [str(i) for i in range(2017, 2025)]
    periodos = {str(r["id"]) for r in get("v3/agregados/6579/periodos")}
    estimadas = [a for a in anos if a in periodos]
    pop = conferir(nomes, 6579, estimadas, 9324)
    idades = [str(i) for i in range(6575,6582)]
    filtro = "2[6794]|287[100362," + ",".join(idades) + "]|286[113635]"
    censo = conferir(nomes, 9514, ["2022"], 93, filtro)
    if len(censo)!=232 or len(pop)!=29*len(estimadas):
        raise ValueError("Cobertura inesperada")
    linhas = []
    for ano in anos:
        jovens = None
        if ano=="2022":
            fonte = "Censo 9514"
            totais = {m:censo[m,ano,"100362"] for m in nomes}
            jovens = {m:sum(censo[m,ano,i] for i in idades) for m in nomes}
            if any(not 0 < jovens[m] <= totais[m] for m in nomes):
                raise ValueError("Faixa inválida")
        elif ano in estimadas:
            fonte = "Estimativa 6579"
            totais = {m:pop[m,ano,"total"] for m in nomes}
        else:
            linhas.append([ano,"Não disponível nas tabelas consultadas",None,None,None])
            continue
        if min(totais.values()) <= 0:
            raise ValueError("Município sem população")
        linhas.append([ano,fonte,len(totais),sum(totais.values()),sum(jovens.values()) if jovens else None])
    with (BASE/"populacao.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["ano","fonte","municipios","populacao_rmc","populacao_18_24_rmc"])
        w.writerows(linhas)


if __name__ == "__main__":
    main()
