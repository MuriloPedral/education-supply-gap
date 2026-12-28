# Contrato de dados v1 do Radar Educação

**Status:** aprovado por João e Murilo para a Semana 1.

> **Registro da Semana 1.** A [proposta v1.1](contrato_dados_v1_1.md) identifica as regras em revisão após a auditoria do PR #8. Consulte a [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11) antes de implementar a Silver.

## Escopo

O Radar analisa a oferta de graduação nos 29 municípios da Região Metropolitana de Curitiba (RMC) e estima a demanda potencial a partir do ensino médio. A referência territorial separa 14 municípios do Núcleo Urbano Central (`NUC`) e 15 dos `demais_RMC`.

A conferência dos arquivos começa pela edição de 2024. Na Semana 2, validar também edições anteriores a 2020 do Censo Superior e do Censo Escolar. A análise descritiva contempla 2020–2024 e os anos anteriores que forem comparáveis por indicador. Para o teste do score, priorizar 2017–2024 no Censo Superior e buscar edições mais antigas quando forem comparáveis. Por exemplo, um teste com 2020 como referência usa ingressantes de 2017, 2020 e 2023. Para a previsão de demanda potencial, usar a série comparável do Censo Escolar, com início definido separadamente. Registrar a cobertura e as exclusões por fonte, ano e indicador.

A regra territorial da oferta é o **município do local de oferta**, conforme a fonte. Para EAD, é o município do polo ou local de oferta quando identificável. A demanda potencial usa o **município da escola**. O indicador descreve o público potencial associado a esse município, com possível deslocamento para estudar.

O MVP deve rodar localmente, sem serviço pago, da ingestão ao painel Streamlit. O painel deve permitir seguir um número até a fonte e consultar a oferta, a demanda potencial e a área de captação. A previsão comparada a um baseline e o score de oportunidade seguem os critérios do plano de dez semanas. A cobertura validada das fontes determina quais indicadores podem ser exibidos.

## Referências e passagem dos dados

| Arquivo | Campos mínimos e regra |
| --- | --- |
| `config/municipios_rmc.csv` | `co_municipio` (texto, sete dígitos e único), `no_municipio` (texto) e `classificacao_rmc` (`NUC` ou `demais_RMC`). A lista orienta filtros, dimensões e mapas. |
| `config/mapa_cursos.csv` | `co_cine_rotulo` (texto, chave única), `no_cine_rotulo`, `grupo_curso` e `grande_area` (texto). João fecha o mapa com os rótulos da Silver do Censo Superior. Cada grupo tem uma única grande área. Cursos sem classificação ficam em `Outros`, que aparece uma única vez na dimensão, com cobertura do mapeamento registrada. |

Os caminhos abaixo representam tabelas Delta locais. Murilo entrega um lote completo da Silver em `data/warehouse_in/<nome_da_tabela>/` para o dbt. O lote principal contém `dim_municipio_ref`, `censo_superior_cursos`, `censo_escolar_escolas` e `populacao_municipio`. O cadastro `ies` só é exigido quando um modelo habilitado depender dele. Se usado, Murilo entrega `data/warehouse_in/ies/`, com chave `ano` + `co_ies`, `no_ies` e, para análise por grupo educacional, `no_mantenedora` quando disponível.

| Dados tratados (Silver) | Uma linha representa | Campos que a etapa seguinte recebe | Entrega |
| --- | --- | --- | --- |
| `data/silver/dim_municipio_ref/` | Um município da lista oficial | `co_municipio`, `no_municipio`, `classificacao_rmc`, `sg_uf`, `no_regiao` (texto) | Murilo, a partir da referência preparada por João |
| `data/silver/censo_superior_cursos/` | Um registro de oferta na granularidade confirmada para a edição | `ano`, `co_ies`, `no_ies` quando disponível, `co_curso`, `co_municipio` de oferta quando validado, `tp_modalidade` (código da fonte), `modalidade` (texto padronizado), `co_cine_rotulo`, `qt_vagas`, `qt_ingressantes`, `qt_matriculas`, `qt_concluintes`. As colunas `qt_*` são contagens inteiras. | Murilo |
| `data/silver/censo_escolar_escolas/` | Uma escola em um ano, chave `ano` + `co_entidade` | `ano`, `co_entidade`, `co_municipio` da escola, `qt_matriculas_em` (inteiro), `qt_concluintes_em_proxy` (decimal). O campo de matrículas da última série entra quando disponível. | João |
| `data/silver/populacao_municipio/` | Um município em um ano, chave `co_municipio` + `ano` | `co_municipio`, `ano`, `populacao` (inteiro) e `populacao_18_24` (inteiro, condicionada à disponibilidade) | João |

Na passagem via Parquet, os nomes e tipos da Silver são preservados. Os campos `ano` usam `INTEGER`, códigos e demais textos usam `STRING`, contagens escolares e da oferta usam `INTEGER`, população usa `BIGINT` e `qt_concluintes_em_proxy` usa `DOUBLE`. As chaves são obrigatórias nas linhas aptas para análise. `no_ies`, `no_mantenedora`, `co_cine_rotulo`, contagens sem cobertura, população e proxy podem ser nulos, com cobertura registrada. Exportar `populacao_18_24` como coluna nullable mesmo quando faltar a faixa etária. Registros de auditoria com município ou modalidade inválidos ficam fora dos fatos municipais.

As tabelas do Superior e do Escolar incluem `flag_municipio_invalido` como `BOOLEAN`. O Parquet do Superior também inclui `qt_sit_desvinculado` como `INTEGER` que aceita nulo, para manter o esquema da entrada do dbt quando faltar esse campo na fonte.

Murilo informa no PR o esquema e a cobertura do lote e só libera o dbt após a exportação completa. Cada execução registra o identificador do lote, as versões das entradas Silver, da referência municipal e do mapa CINE e o método D-005 aplicado. Spark e dbt usam as mesmas entradas e regras.

João roda `dbt build` e reconcilia as duas saídas. Na oferta, compara vagas, ingressantes, matrículas e concluintes por município, grupo de curso, modalidade e ano. Na demanda, compara matrículas do ensino médio, população total, população de 18 a 24 anos e proxy por município e ano. Chave ausente, nula ou duplicada, contagem divergente ou valor numérico de um lado com nulo do outro bloqueia a publicação. Para a proxy fracionária, aceite diferença absoluta de até `0,000001` por chave para acomodar arredondamento numérico. A comparação com o INEP é feita à parte, no recorte comum, com cobertura e diferenças registradas. Se a exportação, o build ou os testes falharem, o painel continua usando a última saída validada.

O Censo Superior e o Censo Escolar são do INEP. População, códigos municipais e malha vêm do IBGE. A AMEP é a referência da composição da RMC e do NUC. Para cada arquivo usado, registrar no catálogo a edição, a URL, a data de download, o hash e o dicionário de campos. Se a Silver mantiver registros com município inválido para auditoria, eles ficam fora dos totais municipais.

A chave candidata da Silver Superior é `ano` + `co_ies` + `co_curso` + `co_municipio` + `modalidade`. Se a edição tiver múltiplos locais no mesmo município ou outra divisão válida, confirmar a chave completa e a unidade das contagens antes de deduplicar ou somar. Quando o nome da IES vier de um cadastro separado, cruzá-lo por `ano` + `co_ies` e verificar que o cruzamento preserva o número de registros.

## Tabelas de análise (Gold)

| Tabela e caminho | Uma linha representa e chave | Campos mínimos além da chave |
| --- | --- | --- |
| `data/gold/dim_municipio/` | Um município, `co_municipio` | `no_municipio`, `classificacao_rmc`, `sg_uf`, `no_regiao` (texto) |
| `data/gold/dim_grupo_curso/` | Um grupo, `grupo_curso` | `grande_area` (texto) |
| `data/gold/dim_tempo/` | Um ano, `ano` | Cobre a união dos anos dos fatos, incluindo anos adicionais da série escolar. O recorte exibido no painel é definido à parte. |
| `data/gold/fact_oferta/` | Um município × grupo × modalidade × ano, `co_municipio` + `grupo_curso` + `modalidade` + `ano` | `n_cursos`, `n_ies`, `vagas`, `ingressantes`, `matriculas`, `concluintes` (contagens inteiras). `taxa_ocupacao` (decimal). `hhi_matriculas` (decimal) depende da cobertura institucional válida. |
| `data/gold/fact_demanda/` | Um município × ano, `co_municipio` + `ano` | `matriculas_em` e `populacao` (inteiros), `concluintes_em_proxy` (decimal), `populacao_18_24` (inteiro, se disponível). |
| `data/gold/fact_oferta_ies/` | Um município × IES × grupo × modalidade × ano, `co_municipio` + `co_ies` + `grupo_curso` + `modalidade` + `ano` | `no_ies` (texto, pode ser nulo), `matriculas` (inteiro). Tabela condicionada à validação do vínculo entre matrícula, IES e local de oferta. |

- Códigos e identificadores são texto para preservar zeros à esquerda (`STRING` no Spark e `VARCHAR` no DuckDB). Na Gold, `ano`, `n_cursos` e `n_ies` usam `INTEGER`, os demais inteiros usam `BIGINT` e os valores fracionários usam `DOUBLE`. Para os campos inteiros da Silver, o Parquet mantém o tipo adotado na tabela Delta.
- Na Gold, `modalidade` usa `presencial` ou `ead`. A opção `todas` é um filtro do painel. Códigos de modalidade ainda sem mapeamento ficam registrados para conferência, com a cobertura afetada indicada.
- Chaves da Gold são obrigatórias e únicas. Dimensões precisam cobrir as chaves usadas nos fatos. As 29 linhas da dimensão municipal definem o território. A cobertura dos fatos depende da edição e da métrica.
- Agregar a oferta institucional pela chave de códigos. Resolver `no_ies` pelo cadastro oficial de `ano` + `co_ies` quando disponível. Divergências de nome ficam na auditoria, e o painel exibe o código da IES quando faltar um nome confiável.
- Zero indica contagem zero confirmada pela fonte ou por uma combinação com cobertura comprovada. Informação ausente, inválida ou com cobertura insuficiente fica nula ou sem linha, conforme a tabela, com motivo informado na auditoria. Denominador zero ou ausente gera taxa nula.
- Contar cursos e IES distintos no recorte solicitado. Para ampliar o recorte, calcular novamente com os identificadores da base de origem. Calcular taxas com numerador e denominador no mesmo recorte e com cobertura compatível. Rotular resultados de cobertura parcial e exibir taxas indisponíveis como tal.

## Regras das métricas

| Métrica | Regra |
| --- | --- |
| Oferta de graduação | Somar vagas, ingressantes, matrículas e concluintes de todas as IES dentro do recorte comprovado. Aplicar o mapa CINE e manter presencial e EAD identificados. |
| Taxa de ocupação | `ingressantes / vagas`. |
| Vagas por mil jovens | `vagas / populacao_18_24 × 1.000`. Se só houver população geral, o indicador alternativo se chama **Vagas por mil habitantes**. |
| Demanda potencial (D-005) | Usar as matrículas da última série do ensino médio quando forem confiáveis e comparáveis. Caso contrário, usar as matrículas do ensino médio regular divididas por três para a série comparável. Aplicar o método escolhido a toda a série, mantendo nulos os valores ausentes das escolas. Se houver cobertura incompleta, sinalizar a soma disponível como parcial e registrar a cobertura por município e ano. Registrar método, campos e anos em `docs/decisoes.md` e `docs/metricas.md`. |
| Demanda potencial por vaga | `concluintes_em_proxy / vagas` para o recorte de oferta exibido. O numerador é municipal. Se for usado em vários grupos de curso, somá-lo uma única vez por município e ano. |
| Participação EAD | `matrículas EAD / matrículas totais` quando presencial e EAD tiverem cobertura comparável no mesmo recorte. |
| Concentração de matrículas (HHI) | Somar o quadrado da participação de cada IES nas matrículas do recorte, quando a cobertura por IES e local de oferta estiver validada. |

## Validação das fontes na Semana 2

1. **INEP Censo Superior.** Começar pelos arquivos e pelo dicionário de 2024. Identificar o significado do município, a granularidade de cada arquivo e a chave que liga curso, IES, modalidade e local de oferta às contagens. Conferir presencial e EAD separadamente, testar duplicidades e comparar totais no mesmo recorte com a Sinopse. Repetir a conferência de compatibilidade para cada edição usada na série.
2. **INEP Censo Escolar.** Identificar o município da escola, as matrículas do ensino médio regular e as da última série. Medir valores ausentes e conferir a comparabilidade do campo entre os anos antes de fechar a D-005.
3. **IBGE e AMEP.** Conferir a lista de 29 códigos e a classificação NUC. Registrar quais municípios e anos têm população geral e população de 18 a 24 anos com definição compatível.

Registrar a cobertura da oferta por ano, modalidade e métrica. Aplicar as seguintes regras ao publicar:

- **Município e contagens confirmados.** Manter esses agregados em `fact_oferta`. Publicar `fact_oferta_ies`, Top 10, HHI e contagens distintas de IES somente no recorte em que o vínculo institucional necessário seja verificável.
- **Município ou contagens municipais não confirmados nos microdados.** Usar a Sinopse em uma saída municipal separada, no nível de detalhe que ela sustentar. Informar edição, fonte e cobertura. Grupos de curso e modalidades ausentes ficam indisponíveis. Comparar ou combinar fontes somente quando definição e cobertura forem compatíveis e sem contar a mesma oferta duas vezes.
- **Cobertura das modalidades.** O filtro `todas` só representa o mercado completo quando presencial e EAD forem comparáveis no recorte. Se faltar cobertura, informar qual modalidade está disponível e sinalizar que o total é parcial. O Top 10 regional geral só é publicado com cobertura validada de ambas. O ranking usa o ano comum mais recente validado e soma por `co_ies`, com detalhe por modalidade. Um eventual ranking de outra abrangência fica em `reports/ranking_ies_alternativo.csv`, com ano, critério e território explícitos.

## Entrega e aceite

- **João** propõe o contrato, prepara a referência municipal e o mapa CINE, valida Escolar e IBGE e documenta as métricas. **Murilo** valida com João a estrutura do Superior e entrega suas tabelas e a Gold com caminho, campos, tipos, chave e cobertura descritos no PR. João usa a exportação Parquet para construir e testar o warehouse.
- **Na Semana 1**, João e Murilo revisam escopo, chaves, campos, caminhos e regras deste contrato. A aprovação conjunta permite iniciar os conectores. A verificação das colunas oficiais, do vínculo institucional e das séries comparáveis é parte da Semana 2 e pode atualizar o contrato.
- **Na integração**, testar a referência com os 29 municípios (14 `NUC` e 15 `demais_RMC`), as chaves e a cobertura das tabelas e a reconciliação do mesmo lote. Mudanças incompatíveis em chaves, nomes, tipos ou caminhos passam por revisão da dupla antes do merge em `develop`.
- **Antes da publicação**, aplicar a política R.17 às saídas do painel e às exportações públicas. Para métricas protegidas, a etapa de publicação exige uma base válida `n_base`, oculta a contagem exata e as métricas sensíveis abaixo de `k=10` e verifica se totais e subtotais permitem deduzir valores omitidos. A versão ativa só muda após a reconciliação e os testes de qualidade e privacidade. O painel lê o lote protegido em `data/painel_publicado/`, separado do warehouse e dos Parquets de trabalho, e diferencia zero confirmado, dado ausente e célula suprimida.
- **Para aceitar o fluxo de ponta a ponta**, rodar a amostra sintética por comando e no Airflow local, conferir o painel e repetir a carga com chaves e valores iguais. Simular uma falha na exportação Parquet, confirmar que a versão ativa permaneceu disponível e comparar a saída da recuperação com a execução limpa. Guardar os logs e uma consulta que demonstre a origem de uma métrica municipal.

## Referências do projeto

- Plano de execução em dupla do Radar Educação.
- Guia técnico do Radar Educação, com a lista territorial no Passo 0.3 e a política de publicação na seção R.17.
