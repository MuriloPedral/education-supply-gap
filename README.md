# Radar de Oferta e Demanda de Cursos Superiores

Como variam as matrículas, os ingressantes, os concluintes da graduação e a oferta presencial entre municípios, modalidades e grupos de curso da Região Metropolitana de Curitiba?

O Radar compara dados públicos do Inep e do IBGE entre 2017 e 2024. A referência histórica reúne 29 municípios, 14 no Núcleo Urbano Central e 15 nos demais municípios da RMC. Cada indicador usa apenas anos e recortes com cobertura comparável.

## Como interpretar os dados

- Na graduação, o território corresponde ao local de oferta ou polo identificado. A sede da instituição é uma informação separada.
- No ensino médio, as matrículas declaradas mostram o contexto do município da escola. Esses dados não medem quantos estudantes pretendem ingressar na graduação.
- Matrículas, ingressantes e concluintes podem ser comparados por modalidade quando houver cobertura. Vagas, inscrições e contagem municipal de cursos ficam restritas ao presencial.
- Uma ausência de informação não equivale a zero. O painel deverá mostrar a fonte, o ano, a cobertura e os limites de comparação.

## Estado do projeto

O MVP prevê processamento local em camadas Bronze, Silver e Gold, conferência entre Spark e dbt e um painel em Streamlit. A equipe está validando as fontes e a ingestão. A publicação de rankings, previsões e resultados experimentais depende das verificações descritas nas [decisões metodológicas](docs/decisoes.md).

## Como acompanhar e testar

Consulte o [escopo da Semana 2](docs/escopo_semana2.md), o [catálogo](docs/data_catalog.md), as [métricas](docs/metricas.md) e a [proposta de revisão do contrato](docs/contrato_dados_v1_1.md). A [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11) registra as decisões pendentes.

Na raiz do repositório, com Python 3.12 em ambiente virtual ativo, execute os testes de regras sem baixar os microdados.

```powershell
python -m pip install -r scripts/semana2/requirements.txt
python scripts/semana2/test_regras.py
```

Veja as [instruções da auditoria](scripts/semana2/README.md) e a [entrega do downloader](https://github.com/MuriloPedral/education-supply-gap/pull/10). Dados brutos e saídas internas permanecem locais.
