"""Auditoria interna do Censo Escolar 2017–24. Requer pandas e openpyxl."""
import hashlib
import io
import zipfile

import openpyxl
import pandas as pd

from caminhos import BASE, ROOT, localizar_zip
MED = "QT_MAT_MED"
CURSOS = [MED + "_" + x for x in ("PROP", "CT", "NM")]
SERIES = {c: [f"{c}_{s}" for s in ("1", "2", "3", "4", "NS")
              if not (c.endswith("NM") and s == "NS")] for c in CURSOS}
DETALHE = sum(SERIES.values(), [])
CONTAGENS = [MED, *CURSOS, MED + "_INT", "QT_TUR_MED"]
CHAVES = ["NU_ANO_CENSO", "CO_ENTIDADE", "CO_MUNICIPIO", "TP_SITUACAO_FUNCIONAMENTO",
          "TP_DEPENDENCIA", "TP_LOCALIZACAO", "IN_MED"]
CAMPOS = CHAVES + CONTAGENS + DETALHE


def dicionario(z, ano, header):
    livros = [n for n in z.namelist() if n.lower().endswith(".xlsx")
              and "~$" not in n and "dicion" in n.lower()]
    for nome in livros:
        wb = openpyxl.load_workbook(io.BytesIO(z.read(nome)), read_only=True, data_only=True)
        for aba in wb.worksheets:
            linhas = {r[1]: r for r in aba.values if len(r) >= 6 and r[1] in CAMPOS}
            if MED not in linhas:
                continue
            for campo in CAMPOS:
                r = linhas.get(campo, (None,) * 6)
                yield dict(ano=ano, campo=campo, no_csv=int(campo in header),
                           no_dicionario=int(campo in linhas), aba=aba.title,
                           descricao=" ".join(str(r[2] or "").split()),
                           categoria=" ".join(str(r[5] or "").split()))
            return
    raise ValueError(f"Sem dicionário reconhecido em {ano}: {livros}")


def auditar(path, ano, municipios):
    with zipfile.ZipFile(path) as z:
        nome, = [n for n in z.namelist() if n.lower().endswith(f"microdados_ed_basica_{ano}.csv")]
        with z.open(nome) as f:
            df = pd.read_csv(f, sep=";", encoding="latin1", dtype=str, usecols=lambda x: x in CAMPOS)
        dic = list(dicionario(z, ano, df.columns))
    faltam = set(CHAVES + CONTAGENS) - set(CURSOS) - set(df.columns)
    if faltam:
        raise ValueError(f"{ano} campos ausentes {faltam}")
    if not df.NU_ANO_CENSO.eq(str(ano)).all() or df.CO_ENTIDADE.isna().any() or not df.CO_ENTIDADE.is_unique:
        raise ValueError(f"{ano} revisar ano e chave da escola")
    r = df[df.CO_MUNICIPIO.isin(municipios)].copy()
    tem_series = set(DETALHE).issubset(r.columns)
    tem_cursos = set(CURSOS).issubset(r.columns)
    campos = [k for k in CONTAGENS + DETALHE if k in r.columns]
    for c in campos:
        if not r[c].dropna().str.fullmatch("[0-9]+").all():
            raise ValueError(f"{ano} contagem inválida em {c}")
        r[c] = pd.to_numeric(r[c])
    ativo = r.TP_SITUACAO_FUNCIONAMENTO.eq("1")
    medio = r.IN_MED.eq("1")
    em = r[medio]
    aus = r[MED].isna()
    total = em[MED].sum(min_count=len(em))
    divergencias = (medio != r[MED].gt(0)).sum()
    invalida = (~em.TP_DEPENDENCIA.isin(["1","2","3","4"]) | ~em.TP_LOCALIZACAO.isin(["1","2"])).sum()
    resultado = dict(ano=ano, escolas_rmc=len(r), municipios_em=em.CO_MUNICIPIO.nunique(),
        escolas_em=len(em), total_ausente=aus.sum(), ativas_total_ausente=(ativo & aus).sum(),
        municipios_ativas_total_ausente=r.loc[ativo & aus, "CO_MUNICIPIO"].nunique(),
        ativas_in_med_ausente=(ativo & r.IN_MED.isna()).sum(), sem_indicador_ou_total_em=em[campos].isna().any(axis=1).sum(),
        in_med_diverge=divergencias, em_inativas=(medio & ~ativo).sum(), rede_local_invalidos=invalida,
        divergencias_cursos=em[MED].ne(em[CURSOS].sum(axis=1, min_count=3)).sum() if tem_cursos else None,
        integral_supera_total=em.QT_MAT_MED_INT.gt(em[MED]).sum(),
        em_sem_turmas=em.QT_TUR_MED.le(0).sum(), matriculas=total,
        publicas=em.loc[em.TP_DEPENDENCIA.isin(["1","2","3"]), MED].sum(min_count=1),
        privadas=em.loc[em.TP_DEPENDENCIA.eq("4"), MED].sum(min_count=1),
        rurais=em.loc[em.TP_LOCALIZACAO.eq("2"), MED].sum(min_count=1),
        turmas=em.QT_TUR_MED.sum(min_count=len(em)),
        tecnico=em.QT_MAT_MED_CT.sum(min_count=len(em)) if tem_cursos else None,
        integral=em.QT_MAT_MED_INT.sum(min_count=len(em)), series=int(tem_series),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if tem_series:
        resultado["divergencias_series"] = sum(
            em[c].ne(em[cols].sum(axis=1, min_count=len(cols))).sum() for c, cols in SERIES.items())
        for s in ["3", "4", "NS"]:
            cols = [x for x in DETALHE if x.endswith("_" + s)]
            resultado["escolas_" + s] = em[cols].gt(0).any(axis=1).sum()
            resultado["matriculas_" + s] = em[cols].sum(min_count=len(em)).sum(min_count=len(cols))
    cobertura = []
    for m in municipios:
        incompleta = bool((ativo & (aus | r.IN_MED.isna()) & r.CO_MUNICIPIO.eq(m)).any())
        cobertura.append(dict(ano=ano, co_municipio=m,
                              tem_registro_em=int(em.CO_MUNICIPIO.eq(m).any()),
                              escola_ativa_sem_informacao=int(incompleta)))
    return resultado, dic, cobertura


def main():
    municipios = pd.read_csv(ROOT / "config/municipios_rmc.csv", dtype=str).co_municipio
    if len(municipios) != 29 or not municipios.is_unique or not municipios.str.fullmatch("[0-9]{7}").all():
        raise ValueError("Referência territorial inválida")
    resultados, campos, cobertura = [], [], []
    for ano in range(2017, 2025):
        path = localizar_zip("escolar.zip" if ano == 2024 else f"escolar_{ano}.zip")
        if not path.exists() or not zipfile.is_zipfile(path):
            print(ano, "pendente", flush=True)
            continue
        res, dic, status = auditar(path, ano, municipios)
        cobertura.extend(status)
        print(ano, res["matriculas"], flush=True)
        resultados.append(res)
        campos.extend(dic)
    if not resultados:
        raise ValueError("Nenhuma edição disponível")
    for nome, dados in [("escolar", resultados), ("escolar_campos", campos),
                        ("escolar_cobertura", cobertura)]:
        pd.DataFrame(dados).to_csv(BASE / (nome + ".csv"), index=False, float_format="%.0f")
    if len(resultados) != 8:
        raise SystemExit("Série incompleta. Resultados parciais.")
    testes = ["sem_indicador_ou_total_em", "in_med_diverge", "em_inativas", "rede_local_invalidos",
              "divergencias_cursos", "integral_supera_total", "em_sem_turmas", "divergencias_series"]
    falhas = [(r["ano"], k) for r in resultados for k in testes if r.get(k)]
    falhas += [(r["ano"], "municípios") for r in resultados if r["municipios_em"] != 29]
    falhas += [(r["ano"], r["campo"]) for r in campos if r["no_csv"] and not r["no_dicionario"]]
    if falhas:
        raise SystemExit(f"Revisar antes de usar a série: {falhas}")


if __name__ == "__main__":
    main()
