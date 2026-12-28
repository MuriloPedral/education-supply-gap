# Contrato de dados v1.1 | Radar de Educação

**Proposta de Murilo para revisão do João** · [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11) · [PR #12](https://github.com/MuriloPedral/education-supply-gap/pull/12)

O [contrato v1](contrato_dados_v1.md) registra o acordo da Semana 1. Ao aprovar esta revisão, a dupla substitui as regras conflitantes da v1 pelas regras abaixo. As [decisões](decisoes.md), o [catálogo](data_catalog.md) e as [métricas](metricas.md) complementam este documento.

A Semana 2 define a interface lógica, as regras de junção e os testes de aceite. A equipe implementará a Silver na Semana 3 e a Gold e o warehouse na Semana 4. Os caminhos indicam a interface esperada. Particionamento, tabelas auxiliares e disposição física ainda podem mudar em conjunto.

## 1. Pergunta e limites

Como variam matrículas, ingressantes, concluintes da graduação, oferta presencial e contexto escolar nos 29 municípios da RMC entre 2017 e 2024? Manter a divisão histórica de 14 municípios do núcleo e 15 dos demais. Usar apenas anos comparáveis por indicador.

A graduação usa o local de oferta ou polo. A sede institucional, o município da escola e a residência são conceitos distintos. Excluir exterior e agregados nacionais dos fatos municipais. O ensino médio descreve matrículas declaradas. Retirar a proxy de concluintes, a divisão por três, a demanda por vaga e qualquer inferência de procura individual ou demanda reprimida.

## 2. Entradas e lote reproduzível

Para as fontes ZIP, ler uma vez por execução `data/raw/<destino>/_manifest.json`. Resolver o ano como texto, o ZIP relativo à pasta da fonte e cada arquivo extraído ao lado do ZIP. Separar cursos e IES. Ler os anexos 8.2 e 8.3 da Sinopse como ODS. O [IBGE](ingestao_ibge.md) tem manifesto próprio por lote.

A Bronze preserva as colunas nacionais como texto, inclusive zeros à esquerda. Distinguir vazio de zero e conservar os metadados de [origem e ingestão](ingestao_escolar.md). Conferir hash, cabeçalho, ano, largura e contagem por tabela e edição. Reprocessar sem duplicação. Uma falha preserva o lote ativo anterior.

Cada lote integrado recebe um registro imutável identificado por `lote`, com instante UTC, versão do código, esquema e parâmetros. Para cada entrada, guardar fonte, ano, caminho relativo da versão lida, lote de origem, versão e SHA-256 de cada arquivo, inclusive a referência municipal e o mapa CINE quando usado. Para Delta, guardar também a versão da tabela. Preservar arquivos e versões referenciados. Um ponteiro para o manifesto ativo é insuficiente. Testar a reprodução do lote anterior após uma nova carga e rejeitar divergências de hash.

## 3. Interface lógica da Silver e do Parquet

Endereços previstos em `data/silver/<tabela>/` e `data/warehouse_in/<tabela>/`. Preservar nomes e tipos na exportação. Usar INTEGER em anos e contagens originais validadas, BIGINT para população e somas, STRING para identificadores, categorias, estados e nomes, BOOLEAN para sinalizadores e DOUBLE para razões. Validar limites antes de converter. Não truncar valores nem completar ausências com zero.

| Tabela | Granularidade e chave | Campos estruturais |
|---|---|---|
| `dim_municipio_ref` · Murilo | Um município por `co_municipio` de sete dígitos | `no_municipio`, `classificacao_rmc`, `sg_uf`, `no_regiao`. Exigir 29 códigos únicos |
| `ies` · Murilo | Uma instituição nacional por `ano` e `co_ies` | `no_ies`, `co_municipio_ies` da sede e `no_mantenedora` quando disponível |
| `censo_superior_cursos` · Murilo | Registro de graduação. Chave candidata conjunta em `ano`, `co_ies`, `co_curso`, `co_municipio`, `tp_modalidade`, `tp_dimensao` | `tp_nivel_academico`, `modalidade`, `co_cine_rotulo`, `no_cine_rotulo`, `flag_municipio_invalido` e grupos A–D |
| `censo_escolar_escolas` · João | Uma escola por `ano` e `co_entidade` | `co_municipio` da escola, `flag_municipio_invalido` e grupo E |
| `populacao_municipio` · João | Um município por `ano` e `co_municipio` | `populacao`, `populacao_18_24`, `ano_referencia`, `tabela`, `metodo`, `cobertura_total` e `cobertura_18_24` |

Exigir chaves completas e únicas nas linhas aptas para os fatos. Se houver vários locais por chave candidata, investigar a unidade e ampliar a chave quando justificável antes de somar ou deduplicar. Conservar chaves municipais inválidas na Silver para auditoria, quantificar as linhas e ingressantes afetados e excluí-las dos fatos. Registros válidos fora da RMC ficam fora da análise municipal. Nomes, sede, mapeamento e medidas sem cobertura admitem nulo com motivo. Manter os códigos de origem.

### Campos A–E e transformações

Na Silver, converter os nomes de origem para minúsculas. Mapear `NU_ANO_CENSO` para `ano`, `TP_MODALIDADE_ENSINO` para `tp_modalidade`, `QT_MAT` para `qt_matriculas`, `QT_ING` para `qt_ingressantes`, `QT_CONC` para `qt_concluintes`, `QT_VG_TOTAL` para `qt_vagas` e `QT_MAT_MED` para `qt_matriculas_em`. As aberturas mantêm os nomes originais em minúsculas. As listas entre chaves expandem uma coluna por sufixo.

| Grupo | Medidas e atributos mínimos | Controles |
|---|---|---|
| A · Instituições | Chaves de oferta, CINE, cadastro de IES e `qt_matriculas` | Cruzar muitos para um por ano e IES. Exigir vínculo único para o ranking. Conferir linhas e matrículas por modalidade antes e depois |
| B · Ingressantes | `qt_ingressantes`, `qt_ing_{0_17,18_24,25_29,30_34,35_39,40_49,50_59,60_mais}`, `qt_ing_{procescpublica,procescprivada,procnaoinformada}` | Reconciliar separadamente idade e rede de origem. Não inventar cruzamentos entre distribuições |
| C · Oferta presencial | `qt_vagas`, `qt_inscrito_total`, `qt_vg_total_{diurno,noturno}`, `qt_inscrito_total_{diurno,noturno}`, `qt_insc_vg_nova`, `qt_vg_{nova,remanesc,prog_especial}`, `qt_ing_vg_{nova,remanesc,prog_especial}`, `qt_ing_outra_forma` | Preservar componentes inclusive quando a razão for nula. Vagas, inscrições e contagem municipal de cursos são inaplicáveis para EaD |
| D · Matrículas | `qt_matriculas`, `qt_concluintes`, `qt_mat_{fem,masc,diurno,noturno}`, `tp_rede`, `tp_grau_academico` e `qt_sit_desvinculado` quando disponível | Turno presencial. Manter grau 0 de 2022 separado e sinalizar grau ausente |
| E · Ensino médio | `tp_situacao_funcionamento`, `tp_dependencia`, `tp_localizacao`, `in_med`, `qt_matriculas_em`, `qt_tur_med`, `qt_mat_med_int`, `qt_mat_med_{prop,ct,nm}` e séries disponíveis por categoria (1–4 e NS quando aplicável) | Tempo integral desde 2017. Restringir técnico integrado e séries a 2023–2024. Não somar categorias sobrepostas nem inferir conclusão |

### CINE e cobertura

- Versionar `config/mapa_cursos.csv` por `ano` e `co_cine_rotulo`. Preservar `no_cine_rotulo` original, `grupo_curso`, `grande_area`, `equivalencia_validada` e evidência. Normalizar `CO_CINE_ROTULO2` de 2020 sem perder zeros. A revisão encontrou 11 nomes associados a dois códigos. Exigir uma atribuição por chave anual e equivalência validada entre edições. Bloquear comparação sem evidência e medir o que ficou sem mapeamento.
- Para cada medida e recorte usar `observado`, `zero_confirmado`, `ausente`, `parcial`, `inaplicavel` ou `suprimido`. Uma escola ativa sem total torna parcial a cobertura municipal anual quando houver outras declarações. Sem declaração válida, o total fica nulo. Preservar zeros explícitos e registrar escolas declarantes e faltantes.
- Agregar escolas por município e ano antes de juntar à população. Partir da grade de 29 municípios × 8 anos e juntar os agregados um para um. Exigir 232 chaves distintas, 203 totais populacionais e 29 valores de 18–24 anos. Usar 6579 em 2017–2021 e 2024 e 9514 em 2022. Em 2023 manter as chaves com as duas medidas e `ano_referencia` nulos. Fora de 2022 a faixa jovem fica nula. Controlar as duas coberturas separadamente, sem interpolação.

## 4. Gold, métricas e reconciliação

- **Contexto**. A tabela planejada passa de `fact_demanda` para `fact_contexto_educacional`. Chave única `co_municipio` + `ano`. Entregar matrículas declaradas, escolas, turmas, população, faixa jovem e cobertura por medida. Nunca repetir ou somar o contexto por curso, grupo ou IES. O parâmetro legado `ano_inicio_demanda` indica o início da série escolar.
- **Oferta**. A chave de `fact_oferta` é município × grupo CINE × modalidade × ano. A de `fact_oferta_ies` inclui também `co_ies` e exige vínculo validado. Preservar os componentes para recalcular indicadores e contar identificadores distintos após filtros. Reconciliar os agregados comparáveis com a Sinopse. Seus anexos municipais não comprovam o vínculo institucional.
- **Vagas**. Retirar `taxa_ocupacao`. Calcular separadamente 100 × ingressantes do tipo / vagas do tipo para novas e remanescentes. Calcular inscrições / vagas no mesmo universo, inclusive por turno e tipo com dados disponíveis. Em cada nível, denominador ausente ou não positivo dá razão nula. Preservar as contagens e sinalizar também os agregados que contêm linhas afetadas. Não converter ausências em zero. Somar componentes comparáveis antes de dividir, sem média de razões nem truncamento em 100. A auditoria de 2021 identificou 148 inscrições diurnas em cinco linhas sem vaga diurna. Não inferir ociosidade.
- **Concorrência**. Usar o ano comum mais recente validado e ambas as modalidades no Top 10 geral. Ordenar por matrículas totais de cada código de IES após filtros. Dividir pelas matrículas de todas as instituições no recorte. CR4 e CR10 somam as participações das quatro e dez maiores. HHI = 10.000 × soma dos quadrados das participações fracionárias de todas as IES.
- **Validade do ranking**. Em cada recorte e após cada filtro, divulgar cobertura, exclusões e empates. Simular se a atribuição plausível das matrículas sem vínculo ou território pode alterar integrantes ou posições. Se puder, ou se o limite for desconhecido, suspender a classificação afetada. As 16 e 41 matrículas EaD sem município no Brasil em 2023 e 2024, isoladamente, não mudariam a composição do Top 10 geral da RMC segundo a revisão do João. Isso não garante a ordem ou os recortes filtrados. A divergência nacional de 2024 ainda exige conferência.
- **Spark e dbt**. Exportar as cinco entradas do mesmo lote validado em Parquet. Conferir tipos, chaves, linhas, nulos, cobertura e somas por ano, município e dimensões aplicáveis. Divergências em contagens, duplicação, chaves ausentes e nulo de um lado com valor do outro impedem publicação. Comparar componentes antes de arredondar razões. Manter o último lote aprovado em caso de falha.

## 5. Privacidade e experimentos

Aplicar R.17 antes de expor dados no painel ou em exportações. Para cada indicador sensível registrar a unidade, o universo, a base válida `n_base`, a fórmula, o lote e o teste. Usar matrículas elegíveis para composição de matrículas e participação institucional, ingressantes elegíveis para perfil de ingresso, matrículas declaradas do médio para composição escolar e escolas elegíveis para contagens de escolas. Proteger também a contagem sensível da célula. Vagas, turmas e inscrições não comprovam, por si, a quantidade de pessoas. Exigir uma base de proteção validada para cada outra métrica sensível.

Bloquear a divulgação quando a base for desconhecida, inválida ou inferior a 10. Ocultar também valores derivados que revelem a célula. Testar bases 9, 10 e ausente e aplicar supressão complementar quando filtros, diferenças, totais ou subtotais permitirem dedução. Só publicar a saída protegida.

Prever apenas contagens observadas, com validação temporal sem vazamento e comparação contra referência simples. Manter o score experimental e divulgar resultados preditivos somente se houver ganho consistente. A dupla escolhe os indicadores do painel na Semana 8.

## 6. Aceite

- **Semana 2** · Registrar na Issue #11 o aceite de Murilo e a revisão do João sobre esta versão, incluindo a mudança de nome da tabela de contexto. Reconciliar a Bronze do Superior em entrega própria.
- **Semana 3** · Testar as chaves candidatas nas oito edições, a preservação após junções e o mapa CINE anual antes de comparar séries.
- **Semana 4** · Validar a reprodução dos lotes e a reconciliação Spark × dbt.
- **Antes de divulgar** · Testar a cobertura do ranking, a privacidade e a recuperação do último lote válido.
