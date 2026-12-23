# Contrato de dados v1.1 | Proposta da Semana 2

**Em revisão conjunta na [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11).** Este documento propõe alterações ao [contrato v1](contrato_dados_v1.md). A aprovação da Semana 1 não se estende automaticamente a esta revisão. Permanecem as regras de v1 que não forem alteradas aqui. Em caso de conflito, registrar a decisão antes de implementar a Silver.

## Recorte e unidade de análise

A série cobre 2017–2024 nos 29 municípios da RMC. Usar somente anos comparáveis por indicador e a divisão histórica de 14 municípios do núcleo e 15 dos demais. A graduação usa o município de oferta ou polo identificado. A sede da IES e o município da escola são dimensões distintas. Excluir da soma municipal os agregados nacionais e o exterior.

## Passagem dos arquivos

O [PR #10](https://github.com/MuriloPedral/education-supply-gap/pull/10) estabelece a estrutura de ingestão. Em `data/raw/<destino>/_manifest.json`, resolver o ano como texto e o caminho do ZIP em relação à pasta da fonte. Os nomes dos arquivos extraídos ficam em `arquivos`. Identificar o lote por fonte, ano e versão. Conferir os arquivos antes de iniciar o processamento e guardar a lista de versões usada em cada lote integrado.

A Bronze preserva os dados nacionais, as colunas originais como texto e os identificadores com zeros à esquerda. Guardar fonte, ano do arquivo, caminho, hash, lote e instante de ingestão. Separar cursos de IES. Ler os anexos ODS da Sinopse separadamente. Comparar as contagens de entrada e saída por ano e tabela e testar a repetição da carga. Só substituir o lote ativo após as validações.

## Proposta para Silver e Parquet

Os caminhos abaixo seguem `data/silver/<tabela>/` e `data/warehouse_in/<tabela>/`. Ano em INTEGER, códigos e rótulos em STRING, contagens em INTEGER, população em BIGINT e sinalizadores em BOOLEAN. Preservar tipos no Parquet. Definir em dupla o dicionário final das aberturas A–E e se ficarão em colunas ou tabelas auxiliares antes de congelar os modelos dbt.

| Tabela e responsável | Chave ou unidade | Campos e controles a confirmar |
|---|---|---|
| `dim_municipio_ref` · Murilo | `co_municipio`, texto de sete dígitos | 29 códigos únicos, nome, classe, UF e região |
| `ies` · Murilo | `ano`, `co_ies` | Cadastro nacional com nome e município da sede. Conferir unicidade antes do cruzamento e preservar a quantidade de linhas dos cursos |
| `censo_superior_cursos` · Murilo | Chave candidata por ano, IES, curso, modalidade e município em cada dimensão | Preservar dimensão, CINE, rede, grau, contagens de ingressantes, matrículas e concluintes. Conferir se há múltiplos locais antes de deduplicar. Reter A–D para a etapa seguinte |
| `censo_escolar_escolas` · João | `ano`, `co_entidade` | Município da escola, funcionamento, oferta de médio, rede, localização, matrículas e turmas. Reter campos E quando disponíveis. Remover `qt_concluintes_em_proxy` |
| `populacao_municipio` · João | `ano`, `co_municipio` | Total, população de 18 a 24 anos, fonte, método e ano de referência. Registrar cobertura mesmo com valores nulos |

- **A–D** incluem o vínculo com IES e sede, idade e rede de origem dos ingressantes, totais e aberturas de vagas, inscrições e ingressantes por tipo ou turno disponível, e composição das matrículas por modalidade, sexo, turno, rede e grau. Em 2020, padronizar `CO_CINE_ROTULO2` na Silver. Preservar grau 0 de 2022 em categoria própria.
- **E** inclui matrículas declaradas, turmas, rede, localização e recortes disponíveis. Série e técnico integrado ficam restritos a 2023–2024. Manter a lacuna de escola ativa sem total. Série cursada não comprova conclusão.
- **População** usa 6579 em 2017–2021 e 2024 e 9514 em 2022. O total de 2023 e a faixa de 18 a 24 anos fora de 2022 ficam nulos. Não interpolar nem repetir valores de outro ano.
- **Cobertura** distingue zero confirmado, ausência, parcialidade, inaplicabilidade e supressão. Manter `flag_municipio_invalido` na Silver e excluir as chaves inválidas dos fatos, medindo o impacto. Preservar lacunas e motivos nas saídas de auditoria.

## Alterações na Gold e nos consumidores

| Tema | Regra proposta em substituição à v1 |
|---|---|
| `fact_demanda` | Manter o nome técnico para contexto escolar e população por município e ano. Retirar `concluintes_em_proxy`, a divisão por três, estimativas de procura e demanda por vaga. Não replicar totais por grupo de curso |
| `fact_oferta` | Preservar a chave município × grupo CINE × modalidade × ano. Vagas, inscrições e contagem municipal de cursos são aplicáveis só ao presencial. Para EaD, usar apenas contagens regionalizáveis |
| Vagas | Retirar `taxa_ocupacao`. Calcular separadamente 100 × ingressantes em vagas novas / vagas novas e 100 × ingressantes em remanescentes / vagas remanescentes. Somar componentes antes da divisão. Denominador ausente ou não positivo gera nulo. Investigar valores acima de 100 sem truncar |
| `fact_oferta_ies` | Exigir cobertura do vínculo institucional e territorial. Recalcular CR4, CR10 e HHI após filtrar. HHI = 10.000 × soma dos quadrados das participações fracionárias de todas as IES no recorte. Top 10 geral exige ambas as modalidades e ano comum validado |
| Avaliação e painel | Comparar previsões de contagens observadas com uma referência simples. Score experimental sujeito a validação temporal. Selecionar indicadores na Semana 8 e aplicar R.17 antes de divulgar |

## Aceite em dupla

- [ ] Murilo documenta os caminhos, as versões e as chaves das entradas de cursos e IES. João confirma os campos escolares, a população, o mapa CINE e o impacto no dbt.
- [ ] Ambos fecham os nomes, tipos e tratamento de nulos de A–E, validam o nome técnico do contexto e registram a decisão na Issue #11 antes da Silver.
- [ ] Ao integrar, comparar Spark e dbt no mesmo lote por chave, incluindo nulos, componentes e cobertura. Retirar a tolerância da antiga proxy. Validar os totais comparáveis com a Sinopse, sem usá-la para comprovar o vínculo por IES.
- [ ] Antes de publicar, testar a proteção R.17, inclusive dedução por filtros e totais, e o retorno ao último lote válido em caso de falha.

Referências da proposta em [decisões](decisoes.md), [métricas](metricas.md) e [catálogo](data_catalog.md).
