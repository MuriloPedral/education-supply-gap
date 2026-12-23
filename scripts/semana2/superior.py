"""Auditoria do cadastro de graduação. Executar superior.py [2017 ... 2024].
Saídas locais de auditoria, sem proteção de publicação. Requer pandas e openpyxl.
"""
import io
import sys
from zipfile import ZipFile
import pandas as pd
from openpyxl import load_workbook

from caminhos import BASE, ROOT, localizar_zip
REF = pd.read_csv(ROOT / 'config/municipios_rmc.csv', dtype=str)
RMC = set(REF.co_municipio)
if len(REF) != 29 or len(RMC) != 29:
    raise ValueError("Referência incompleta")
KEY = 'CO_IES CO_CURSO CO_MUNICIPIO TP_MODALIDADE_ENSINO'.split()
META = KEY + 'NU_ANO_CENSO TP_DIMENSAO TP_NIVEL_ACADEMICO TP_GRAU_ACADEMICO TP_REDE CO_CINE_ROTULO NO_CINE_ROTULO'.split()
AGES = ['QT_ING_' + a for a in '0_17 18_24 25_29 30_34 35_39 40_49 50_59 60_MAIS'.split()]
ORIGIN = 'QT_ING_PROCESCPUBLICA QT_ING_PROCESCPRIVADA QT_ING_PROCNAOINFORMADA'.split()
COMMON = 'QT_MAT QT_ING QT_CONC QT_MAT_FEM QT_MAT_MASC'.split() + AGES + ORIGIN
PHYS = ('QT_VG_TOTAL QT_VG_TOTAL_DIURNO QT_VG_TOTAL_NOTURNO QT_VG_NOVA QT_VG_REMANESC QT_VG_PROG_ESPECIAL '
        'QT_INSCRITO_TOTAL QT_INSCRITO_TOTAL_DIURNO QT_INSCRITO_TOTAL_NOTURNO QT_INSC_VG_NOVA '
        'QT_ING_VG_NOVA QT_ING_VG_REMANESC QT_ING_VG_PROG_ESPECIAL QT_ING_OUTRA_FORMA QT_MAT_DIURNO QT_MAT_NOTURNO').split()
IES = 'NU_ANO_CENSO CO_IES CO_MUNICIPIO_IES NO_IES'.split()


def dictionary(z, year):
    out = []
    for n in z.namelist():
        if n.lower().endswith('.xlsx') and '~$' not in n:
            w = load_workbook(io.BytesIO(z.read(n)), read_only=True)
            for sheet in w:
                for row in sheet.values:
                    for i, x in enumerate(row[:5]):
                        if str(x).strip() in META + COMMON + PHYS + IES + ['CO_CINE_ROTULO2', 'TP_LOC_OFERTA_CURSO']:
                            out.append([year, sheet.title, str(x).strip(),
                                        ' | '.join(' '.join(str(v).split()) for v in row[i+1:i+6] if v is not None)])
                            break
            w.close()
    docs = pd.DataFrame(out, columns=['ano','aba','campo','descricao'])
    docs.to_csv(BASE / f'superior_dicionario_{year}.csv', index=False)
    return set(docs.campo)


def read_data(z, year):
    names = [n for n in z.namelist() if n.lower().endswith('.csv')]
    course, = [n for n in names if 'CURSO' in n.split('/')[-1].upper()]
    ies, = [n for n in names if 'IES' in n.split('/')[-1].upper()]
    params = dict(dtype=str, encoding='latin1', sep=';')
    with z.open(ies) as src:
        inst = pd.read_csv(src, usecols=IES, **params)
    if not inst.NU_ANO_CENSO.eq(str(year)).all() or inst.CO_IES.isna().any() or inst.CO_IES.duplicated().any():
        raise ValueError("Cadastro de IES inconsistente")
    raw = 'CO_CINE_ROTULO2' if year == 2020 else 'CO_CINE_ROTULO'
    cols = [raw if x == 'CO_CINE_ROTULO' else x for x in META + COMMON + PHYS]
    frames = []
    n_unknown = {k: 0 for k in ['1', '2']}
    with z.open(course) as src:
        for part in pd.read_csv(src, usecols=cols, chunksize=25000, **params):
            if not part.NU_ANO_CENSO.eq(str(year)).all():
                raise ValueError("Ano inválido")
            part = part[part.TP_NIVEL_ACADEMICO == '1']
            for dim in n_unknown:
                n_unknown[dim] += int(((part.TP_DIMENSAO == dim) & part.CO_MUNICIPIO.isna()).sum())
            frames.append(part[part.CO_MUNICIPIO.isin(RMC)].copy())
    d = pd.concat(frames, ignore_index=True).rename(columns={raw:'CO_CINE_ROTULO'})
    if d.empty or not (d.TP_DIMENSAO.isin(['1','2']) & d.TP_DIMENSAO.eq(d.TP_MODALIDADE_ENSINO)).all():
        raise ValueError("Dimensão inconsistente")
    d = d.merge(inst, how='left', on=['CO_IES', 'NU_ANO_CENSO'], validate='many_to_one')
    d['CO_CINE_ROTULO'] = d.CO_CINE_ROTULO.str.strip().str.strip('"')
    for c in COMMON + PHYS:
        if not d[c].dropna().str.fullmatch('[0-9]+').all():
            raise ValueError(f"Valor inválido {c}")
        d[c] = pd.to_numeric(d[c])
    return d, n_unknown


def ratio(n, den, scale=100):
    return round(scale * n / den, 4) if den > 0 else None


def check(y, d, dim, missing, docs):
    p = d[d.TP_DIMENSAO == dim]
    if p.empty:
        raise ValueError("Modalidade ausente")
    columns = COMMON + (PHYS if dim == '1' else [])
    issues = {c:int(p[c].isna().sum()) for c in columns if p[c].isna().any()}
    totals = p[columns].sum(skipna=False)
    m = p.QT_MAT.sum(skipna=False)
    i = p.QT_ING.sum(skipna=False)
    ies = p.groupby('CO_IES').QT_MAT.sum().sort_values(ascending=False)
    a = dict(ano=y, modalidade='Presencial' if dim == '1' else 'EaD', linhas=len(p),
             municipios=p.CO_MUNICIPIO.nunique(), sem_municipio_brasil=missing,
             duplicadas=p.duplicated(KEY).sum(), nulos_chave=p[KEY].isna().any(axis=1).sum(),
             sem_nome_ies=p.NO_IES.fillna('').str.strip().eq('').sum(), sem_sede=p.CO_MUNICIPIO_IES.isna().sum(),
             cine_invalido=(~p.CO_CINE_ROTULO.fillna('').str.fullmatch('[0-9]{4}[A-Z][0-9]{2}')).sum(),
             cine_multinome=(p.groupby('CO_CINE_ROTULO').NO_CINE_ROTULO.nunique()>1).sum(),
             faltas_dicionario=' '.join(sorted(set(columns+META+IES)-docs)), nulos=str(issues),
             ies_total=len(ies), ies_ativas=(ies>0).sum(), cr4=ratio(ies.head(4).sum(),m),
             cr10=ratio(ies.head(10).sum(),m), hhi=ratio((ies**2).sum(),m*m,10000),
             pct_sede_externa=ratio(p.loc[p.CO_MUNICIPIO_IES.notna() & ~p.CO_MUNICIPIO_IES.isin(RMC),'QT_MAT'].sum(),m),
             pct_18_24=ratio(totals.QT_ING_18_24,i), pct_em_publica=ratio(totals.QT_ING_PROCESCPUBLICA,i),
             pct_fem=ratio(totals.QT_MAT_FEM,m))
    for k in ['1','2']:
        a['mat_rede_'+k] = p.loc[p.TP_REDE==k,'QT_MAT'].sum()
    for k in ['1','2','3','4']:
        a['mat_grau_'+k] = p.loc[p.TP_GRAU_ACADEMICO==k,'QT_MAT'].sum()
    # Manter o código bruto não documentado sem atribuir grau a cursos ABI.
    if d.TP_GRAU_ACADEMICO.eq('0').any():
        a['mat_grau_0'] = p.loc[p.TP_GRAU_ACADEMICO=='0','QT_MAT'].sum()
    a['mat_sem_grau'] = p.loc[p.TP_GRAU_ACADEMICO.isna(),'QT_MAT'].sum()
    a['rede_invalida'] = (~p.TP_REDE.isin(['1','2'])).sum()
    a['grau_invalido'] = (~p.TP_GRAU_ACADEMICO.dropna().isin(['1','2','3','4'])).sum()
    def balance(label, total, parts):
        a['div_'+label] = (p[total] != p[parts].sum(axis=1,skipna=False)).sum()
    balance('sexo','QT_MAT',['QT_MAT_FEM','QT_MAT_MASC'])
    balance('idade','QT_ING',AGES)
    balance('origem','QT_ING',ORIGIN)
    if dim == '1':
        for total in ['QT_MAT','QT_VG_TOTAL','QT_INSCRITO_TOTAL']:
            balance(total,total,[total+'_DIURNO',total+'_NOTURNO'])
        balance('vagas','QT_VG_TOTAL',['QT_VG_NOVA','QT_VG_REMANESC','QT_VG_PROG_ESPECIAL'])
        balance('ingressos','QT_ING',['QT_ING_VG_NOVA','QT_ING_VG_REMANESC','QT_ING_VG_PROG_ESPECIAL','QT_ING_OUTRA_FORMA'])
        for kind in ['NOVA','REMANESC']:
            n, den = p['QT_ING_VG_'+kind], p['QT_VG_'+kind]
            a['ing_100_'+kind] = ratio(n.sum(skipna=False),den.sum(skipna=False))
            a['excesso_'+kind] = (n>den).sum()
            a['zero_'+kind] = ((n>0)&(den==0)).sum()
        for suffix in ['_TOTAL','_TOTAL_DIURNO','_TOTAL_NOTURNO','_NOVA']:
            field = 'QT_INSC_VG_NOVA' if suffix=='_NOVA' else 'QT_INSCRITO'+suffix
            a['inscr_vaga'+suffix] = ratio(totals[field],totals['QT_VG'+suffix],1)
            a['inscr_sem_vaga'+suffix] = ((p[field]>0)&(p['QT_VG'+suffix]==0)).sum()
    return {**a, **totals.to_dict()}


def run(y):
    path = localizar_zip('superior.zip' if y==2024 else f'superior_{y}.zip')
    with ZipFile(path) as z:
        docs = dictionary(z,y)
        d, missing = read_data(z,y)
    out = [check(y,d,k,missing[k],docs) for k in ['1','2']]
    key = ['CO_MUNICIPIO','CO_CINE_ROTULO','TP_DIMENSAO']
    measures = ['QT_ING','QT_MAT','QT_CONC','QT_VG_TOTAL','QT_INSCRITO_TOTAL']
    groups = d.groupby(key,dropna=False)[measures].sum(min_count=1).reset_index()
    groups.loc[groups.TP_DIMENSAO=='2',measures[-2:]] = None
    groups.to_csv(BASE/f'superior_chaves_{y}.csv',index=False)
    for label, code, name in [('cine','CO_CINE_ROTULO','NO_CINE_ROTULO'), ('ies','CO_IES','NO_IES')]:
        pairs = d[[code,name]].drop_duplicates().assign(ano=y)
        pairs.to_csv(BASE/f'superior_{label}_{y}.csv',index=False)
    ies = d.groupby('CO_IES').QT_MAT.sum().sort_values(ascending=False)
    out.append(dict(ano=y, modalidade='Total', ies_total=len(ies), ies_ativas=(ies>0).sum(),
                    cr4=ratio(ies.head(4).sum(),ies.sum()), cr10=ratio(ies.head(10).sum(),ies.sum()),
                    hhi=ratio((ies**2).sum(),ies.sum()**2,10000), QT_MAT=ies.sum(),
                    empate_10=ies.iloc[9]==ies.iloc[10] if len(ies)>10 else None,
                    ies_ambas=sum(a['ies_ativas'] for a in out)-(ies>0).sum()))
    pd.DataFrame(out).to_csv(BASE/f'superior_resumo_{y}.csv',index=False)
    print(y,[(r['modalidade'],r['QT_MAT'],r.get('duplicadas'),r.get('nulos')) for r in out],flush=True)


if __name__=='__main__':
    for year in (list(map(int,sys.argv[1:])) or list(range(2017,2025))):
        run(year)
