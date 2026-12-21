"""Consolida as conferências anuais. Não é uma exportação pública."""
from revisar import BASE, ler
import csv

def por_ano(nome):
    dados = ler(BASE/nome)
    if sorted(int(r["ano"]) for r in dados) != list(range(2017, 2025)):
        raise ValueError(f"Série incompleta ou duplicada em {nome}")
    return {r["ano"]:r for r in dados}

def numero(d,k):
    valor = float(d[k])
    if not valor.is_integer() or valor<0:
        raise ValueError((k,valor))
    return int(valor)

def validar_populacao(dados):
    for ano, linha in dados.items():
        if ano == "2023":
            if any(linha[k] for k in ("municipios", "populacao_rmc", "populacao_18_24_rmc")):
                raise ValueError("Sem denominador em 2023")
            continue
        total = numero(linha, "populacao_rmc")
        if numero(linha, "municipios") != 29 or not total:
            raise ValueError(f"Cobertura demográfica inválida em {ano}")
        if ano == "2022":
            if not 0 < numero(linha, "populacao_18_24_rmc") <= total:
                raise ValueError("População jovem inválida")
        elif linha["populacao_18_24_rmc"]:
            raise ValueError(f"Sem denominador jovem em {ano}")


def consolidar():
    escolas = por_ano("escolar.csv")
    populacao = por_ano("populacao.csv")
    validar_populacao(populacao)
    resumo, opcoes = [], []
    for ano,e in escolas.items():
        dados = ler(BASE/f"superior_resumo_{ano}.csv")
        sup = {r["modalidade"]:r for r in dados}
        if len(dados)!=3 or set(sup)!={"Presencial","EaD","Total"}:
            raise ValueError(f"Modalidades ausentes em {ano}")
        testes = ler(BASE/f"sinopse_{ano}.csv")
        col = {"MATT":"QT_MAT","INGR":"QT_ING","CONCLT":"QT_CONC",
               "VAGT":"QT_VG_TOTAL","INSCRT":"QT_INSCRITO_TOTAL"}
        esperado = {(m,n,k) for m in ("Presencial","EaD") for n in ("municipio","municipio_cine")
                    for k in col if m=="Presencial" or k not in ("VAGT","INSCRT")}
        if len(testes)!=len(esperado) or {(r["modalidade"],r["nivel"],r["metrica"]) for r in testes}!=esperado:
            raise ValueError(f"Cruzamentos incompletos para {ano}")
        for r in testes:
            total = numero(sup[r["modalidade"]],col[r["metrica"]])
            if r["ano"]!=ano or numero(r,"censo")!=total or numero(r,"sinopse")!=total or not numero(r,"comuns") or any(
                numero(r,k) for k in ["so_censo","so_sinopse","divergentes"]):
                raise ValueError(f"Verificar confronto em {ano}: {r}")
        pres,ead,geral = sup["Presencial"],sup["EaD"],sup["Total"]
        revisoes = {r["modalidade"]:r for r in ler(BASE/f"sinopse_revisao_A_{ano}.csv")}
        if set(revisoes)!=set(sup) or any(r["diferencas"] or not numero(r,"testes") for r in revisoes.values()):
            raise ValueError(f"Revisão institucional incompleta em {ano}")
        def adicionar(grupo, recorte, indicador, valor, unidade="contagem"):
            if valor not in (None,""):
                opcoes.append([ano,grupo,recorte,indicador,round(float(valor),4),unidade])
        for recorte,d in sup.items():
            for k,u in [("ies_ativas","contagem"),("cr4","%"),("cr10","%"),("hhi","0-10000"),("ies_ambas","contagem")]:
                adicionar("A",recorte,k,d.get(k),u)
            adicionar("A",recorte,"matriculas_sede_externa_pct",
                100*numero(revisoes[recorte],"matriculas_sede_fora")/numero(d,"QT_MAT"),"%")
            if recorte=="Total":
                continue
            for k in ("pct_18_24","pct_em_publica"):
                adicionar("B",recorte,k,d[k],"%")
            adicionar("B",recorte,"origem_desconhecida_pct",100*numero(d,"QT_ING_PROCNAOINFORMADA")/numero(d,"QT_ING"),"%")
            for k in ("QT_MAT_FEM","QT_MAT_MASC","mat_rede_1","mat_rede_2","mat_grau_1","mat_grau_2",
                      "mat_grau_3","mat_grau_4","mat_sem_grau","mat_grau_0","QT_MAT_DIURNO","QT_MAT_NOTURNO"):
                adicionar("D",recorte,k,d.get(k))
        for k in ("inscr_vaga_TOTAL","inscr_vaga_TOTAL_DIURNO","inscr_vaga_TOTAL_NOTURNO","inscr_vaga_NOVA",
                  "ing_100_NOVA","ing_100_REMANESC"):
            adicionar("C","Presencial",k,pres[k],"inscrições/vaga" if k.startswith("inscr") else "ingressantes/100 vagas")
        adicionar("C","Presencial","vagas_noturnas_pct",100*numero(pres,"QT_VG_TOTAL_NOTURNO")/numero(pres,"QT_VG_TOTAL"),"%")
        adicionar("D","Total","matriculas_ead_pct",100*numero(ead,"QT_MAT")/numero(geral,"QT_MAT"),"%")
        for k in ("escolas_em","matriculas","publicas","privadas","rurais","turmas","tecnico","integral"):
            adicionar("E","Ensino médio",k,e[k])
        adicionar("E","Ensino médio","matriculas_por_turma",numero(e,"matriculas")/numero(e,"turmas"),"matrículas/turma")
        for k in ("tecnico","integral"):
            if e[k]:
                adicionar("E","Ensino médio",k+"_pct",100*numero(e,k)/numero(e,"matriculas"),"%")
        mat = numero(geral,"QT_MAT")
        if numero(pres,"QT_MAT")+numero(ead,"QT_MAT") != mat:
            raise ValueError(f"Soma municipal inconsistente em {ano}")
        if numero(e,"matriculas") != numero(e,"publicas")+numero(e,"privadas"):
            raise ValueError(f"Rede escolar em {ano}")
        resumo.append(dict(ano=ano,matriculas_presenciais=numero(pres,"QT_MAT"),
            matriculas_ead=numero(ead,"QT_MAT"),matriculas_graduacao=mat,
            ingressantes=numero(pres,"QT_ING")+numero(ead,"QT_ING"),
            concluintes=numero(pres,"QT_CONC")+numero(ead,"QT_CONC"),
            vagas_presenciais=numero(pres,"QT_VG_TOTAL"),inscricoes_presenciais=numero(pres,"QT_INSCRITO_TOTAL"),
            ies_com_matriculas=numero(geral,"ies_ativas"),parcela_top10_pct=geral["cr10"],
            escolas_com_em=numero(e,"escolas_em"),matriculas_em_declaradas=numero(e,"matriculas"),
            escolas_ativas_sem_total=numero(e,"ativas_total_ausente"),
            populacao=populacao[ano]["populacao_rmc"],populacao_18_24=populacao[ano]["populacao_18_24_rmc"],
            combinacoes_municipio_cine_modalidade=sum(numero(r,"comuns") for r in testes
                if r["nivel"]=="municipio_cine" and r["metrica"]=="MATT")))
    with (BASE/"serie_rmc.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(resumo[0]))
        w.writeheader()
        w.writerows(resumo)
    with (BASE/"indicadores_anuais.csv").open("w",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["ano","grupo","recorte","indicador","valor","unidade"])
        w.writerows(opcoes)

if __name__=="__main__":
    consolidar()
