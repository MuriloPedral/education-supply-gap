# Decisões metodológicas da Semana 2

João aprovou as regras abaixo para a preparação e a auditoria. A [proposta v1.1](contrato_dados_v1_1.md) detalha a aplicação dessas regras e os ajustes solicitados na revisão do PR #12. A lista de [métricas](metricas.md) conserva opções para a escolha do painel.

## Regras de implementação

- **D-001** Agregar graduação por ano, município de oferta, grupo CINE e modalidade, preservando a IES para análises de concorrência. Agregar contexto escolar e população por município e ano, sem replicar seus totais por curso.
- **D-002** Separar as modalidades conforme P-02. Excluir os agregados nacionais e o exterior da soma regional.
- **D-003** Na Silver, manter chaves inválidas com `flag_municipio_invalido`. Excluí-las da Gold e medir linhas e ingressantes afetados por ano. Município válido fora da RMC fica fora do escopo.
- **D-004** Usar a cobertura do [catálogo](data_catalog.md) para população. Uma referência de 2022 publicada em 2023 permanece em 2022.
- **D-005** Medir o contexto do médio com matrículas declaradas no município da escola. Série cursada não comprova conclusão.

## Critérios aprovados por João

| Proposta | Regra |
|---|---|
| P-01 · Cursos | Buscar 25–40 grupos CINE. Atribuir um grupo por ano e código, medir cobertura e verificar a equivalência dos rótulos antes de comparar anos. |
| P-02 · Modalidade | Separar presencial e EaD. Somar apenas métricas comparáveis. Vagas, inscrições e contagem municipal de cursos ficam restritas ao presencial. |
| P-03 · Território | Usar município de oferta ou polo. Guardar chaves inválidas para auditoria e excluí-las dos fatos. |
| P-04 · Ranking | Ordenar por matrículas de graduação por código de IES no ano comum mais recente validado. Exigir cobertura das duas modalidades para o Top 10 geral. |
| P-05 · Ensino médio | Contexto escolar por matrículas declaradas. Retirar estimativa de concluintes e demanda por vaga. Não inferir intenção de cursar graduação. |
| P-06 · Histórico | 2017–2024, sem extensão. Validar continuidade por indicador, explicitar quebras e exclusões. |
| P-07 · Lacunas | Distinguir zero confirmado, ausente, parcial, inaplicável e suprimido. Nunca completar lacunas com zero. |
| P-08 · Vagas | Calcular ingressantes por 100 vagas novas e por 100 remanescentes separadamente. Não inferir ociosidade. |
| P-09 · Concorrência | Recalcular participação, Top 10, CR4, CR10 e HHI de 0 a 10.000 sobre todas as IES do recorte validado após cada filtro. |
| P-10 · População | Usar denominador do mesmo ano e território, sem interpolar. |
| P-11 · RMC | Manter 29 municípios na divisão histórica de 14 no núcleo e 15 nos demais. Registrar que a referência antecede a revisão de 2025. |
| P-12 · Previsões | Avaliar contagens observadas contra referência simples. Publicar apenas após validação temporal satisfatória. |
| P-13 · Score | Testar 1, 2 e 3 anos sem vazamento temporal. Manter experimental enquanto faltar evidência. Não prometer oportunidade comercial. |
| P-14 · Painel | Preservar os campos dos grupos A–E agora. João e Murilo escolhem os indicadores na Semana 8. |
| P-15 · Rastreabilidade | Registrar fonte, edição, fórmula, unidade, cobertura, lote, versão e teste por indicador. |
| P-16 · Privacidade | Aplicar R.17 com base válida, limiar 10, supressão complementar e testes contra dedução por filtros e totais. |


Com janelas simétricas de histórico e acompanhamento, os anos-base possíveis são 2018–2023 para um ano, 2019–2022 para dois e 2020–2021 para três. São limites teóricos. A cobertura de cada indicador pode reduzir essas janelas. A auditoria não testou score ou previsões.
