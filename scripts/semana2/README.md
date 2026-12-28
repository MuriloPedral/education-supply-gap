# Auditoria local da Semana 2

A conferência cobre a RMC de 2017 a 2024. Consulte o [catálogo](../../docs/data_catalog.md), as [decisões](../../docs/decisoes.md) e as [métricas](../../docs/metricas.md). A auditoria dos ZIPs e a conferência das integrações são etapas separadas.

## Instalação e execução

Use Python 3.12 em ambiente virtual na raiz do repositório. Versão testada 3.12.14. Os [24 SHA-256](hashes.txt) identificam os ZIPs originais das três [fontes anuais](../../config/sources.yml). O executor lê os ZIPs indicados em `data/raw/<destino>/_manifest.json` e confere os 24 hashes antes da execução completa. Se faltar a entrada de uma edição, procura o nome histórico em `data/raw/semana2/`. Para usar exclusivamente uma pasta plana, defina `RADAR_ZIPS` para ela. Os nomes históricos seguem a tabela abaixo. Uma entrada inválida do manifesto interrompe a leitura. Não é preciso copiar ou renomear os ZIPs do downloader.

| Fonte | 2017 a 2023 | 2024 |
|---|---|---|
| Superior | superior_ANO.zip | superior.zip |
| Escolar | escolar_ANO.zip | escolar.zip |
| Sinopse | sinopse_ANO.zip | sinopse_ok.zip |

```powershell
python -m pip install -r scripts/semana2/requirements.txt
```

A instalação pode exigir internet. Depois, execute offline na raiz do projeto.

```powershell
python scripts/semana2/test_regras.py
python scripts/semana2/executar.py
```

O executor verifica os hashes antes de processar os arquivos. Se uma edição mudar, investigar antes de atualizar as referências. Ele usa a [série demográfica regional](populacao.csv) preservada para reprodução. Para consultar o IBGE novamente com internet, rode `python scripts/semana2/populacao.py` após a execução e compare a nova saída com a versão preservada. O executor restaura a versão preservada a cada execução.

## Conferir a Bronze Escolar e o IBGE

Para reproduzir a integração, deixe `RADAR_ZIPS` sem definir. Use os manifestos do [downloader](../../docs/ingestao_superior.md), da [Bronze Escolar](../../docs/ingestao_escolar.md) e do [IBGE](../../docs/ingestao_ibge.md). A primeira execução baixa os dados ausentes. A consulta de população é independente de `--todas`.

```powershell
python -m pip install -r requirements.txt -r scripts/semana2/requirements.txt
python -m unittest discover -s tests
python -m src.ingestion.download --todas
python -m src.ingestion.ibge_sidra
python -m src.ingestion.bronze_escolar
python scripts/semana2/executar.py
python scripts/semana2/conferir_integracoes.py
```

O último comando confere os hashes do lote do IBGE e as 232 chaves municipais contra os totais e as lacunas da referência regional. Para cada ano do Escolar, reconta o CSV nacional e compara o cabeçalho e as linhas com o Parquet. Na RMC, confere escolas, municípios, matrículas, turmas, tempo integral, técnico integrado quando disponível e escolas ativas com total ausente. Para verificar o reuso, repita os dois comandos de ingestão de IBGE e Bronze e confirme os mesmos lotes. Para cursos e IES, siga o [guia da Bronze do Censo Superior](../../docs/bronze_superior.md) e execute `python scripts/semana2/conferir_superior.py`.

## Conferências

- [Escolar](escolar.py) verifica escolas, totais, cobertura e dicionários. [Superior](superior.py) verifica chaves, campos e totais. [Revisão B–D](escolar_revisao_bcd.py) confere a redação das variáveis nos dicionários.
- [Sinopse](sinopse.py) conciliou 54.406 valores, incluindo os agregados municipais e 16.588 combinações de ano, município, modalidade e CINE. Os 778 recálculos internos de A a D coincidiram. A Sinopse municipal não identifica instituições. Há linhas EaD sem município em 2023 e 2024 e divergência nacional em 2024. Revisar a cobertura antes de publicar o ranking geral.
- [Recontagem](revisar.py) compara novamente os dois censos em cada ano. [Consolidação](consolidar.py) exige todas as edições e confronta os totais com a Sinopse.

## Limites por ano

| Período | Regra para uso |
|---|---|
| 2017–2024 | Manter os valores anuais observados. Verificar a continuidade de cada código antes de analisar um curso ou instituição ao longo do tempo. O número de municípios com linha varia por modalidade |
| 2020 | O rótulo CINE usa uma coluna com sufixo 2. O cruzamento com a Sinopse conferiu após a normalização |
| 2021 | Investigar 148 inscrições diurnas em cinco linhas sem vaga no turno. A queda nas matrículas declaradas do médio concentra-se na rede pública. Não assumir causa ou usar a queda em previsão sem análise |
| 2022 | Separar 1.451 matrículas com grau 0, sem redistribuição entre graus |
| 2022–2024 | Há 52, 26 e 27 escolas ativas sem total do médio, respectivamente. Exibir matrículas declaradas com a ressalva de cobertura |
| 2023–2024 | Há abertura de técnico integrado e série cursada. Não inferir conclusão ou intenção de cursar graduação |

## Saídas internas

Em `data/auditoria/semana2/`, confira `recontagem.txt` (16 linhas com OK), `serie_rmc.csv` e `indicadores_anuais.csv`. A ausência de uma linha de indicador não significa zero. Os arquivos auxiliares incluem população, resumos anuais, dicionários, cobertura, revisões, chaves por curso, IES e CINE. Use apenas após execução completa. A pasta é ignorada pelo Git. Aplicar R.17 antes de publicar qualquer resultado. Esta auditoria não valida a Bronze, previsões ou score.
