# Indicadores disponíveis para escolha de João e Murilo

Este documento orienta a preparação dos dados. A dupla escolhe as páginas, os indicadores e os filtros ao construir o painel. Os números de auditoria são internos. A [revisão v1.1](contrato_dados_v1_1.md) detalha a interface proposta para os grupos A–E. Nesta auditoria, P-05 substitui a estimativa de concluintes por matrículas declaradas do médio. P-08 substitui a taxa de ocupação por duas razões de ingressantes por 100 vagas, separando novas e remanescentes.

## O que preservar antes de construir o painel

| Grupo | Dados a manter por ano | Indicadores que eles permitem calcular |
|---|---|---|
| A · Concorrência | Município de oferta, modalidade, código IES, município da sede, nome da IES, código de curso, rótulo CINE e matrículas | IES com matrículas, ranking, participação, concentração das 4 e 10 maiores, HHI, IES nas duas modalidades e participação de IES com sede externa |
| B · Ingressantes | Ingressantes totais, por faixa etária e por rede onde concluíram o ensino médio, inclusive origem não informada | Percentual de 18 a 24 anos e percentual com ensino médio público, ambos sobre o total de ingressantes no recorte |
| C · Oferta presencial | Vagas, inscrições e ingressantes com totais e aberturas originais por turno e tipo de vaga | Inscrições por vaga total, nova, diurna e noturna, parcela noturna das vagas, ingressantes por 100 vagas novas e por 100 remanescentes |
| D · Matrículas | Matrículas totais, modalidade, sexo informado, turno presencial, rede da IES e grau acadêmico, inclusive não aplicável | Composição por modalidade, sexo, rede, grau e turno. Manter a categoria sem grau para reconciliar o total |
| E · Ensino médio | Município da escola, código da escola, situação, rede, localização, matrículas, turmas, técnico integrado, tempo integral e séries disponíveis | Escolas com matrículas declaradas, matrículas públicas, privadas e rurais, matrículas por turma e percentuais do técnico integrado e do tempo integral |
| Demografia | População municipal, faixa de 18 a 24 anos quando observada, ano de referência, tabela e método | Vagas presenciais por mil habitantes ou por mil jovens usando o denominador correspondente do mesmo ano |

Manter também ingressantes, matrículas e concluintes por modalidade e identificadores das edições. Preservar nos dados tratados os componentes das razões. A soma de percentuais municipais ou a média simples de razões produz resultados incorretos para a região. Não cruzar idade com rede de origem, por exemplo, quando a fonte trouxer apenas as duas distribuições separadas.

## Regras que evitam interpretações erradas

- Contar as instituições distintas com soma de matrículas positiva **após** os filtros. Calcular as participações sobre todas as matrículas daquele recorte antes de selecionar as maiores IES. Recalcular o HHI com todas as instituições. Usar a escala 0–10.000, equivalente a 10.000 vezes a soma das participações fracionárias ao quadrado. Sede externa não mede deslocamento.
- Contar inscrições, preservando a possibilidade de várias por pessoa. Só dividir por uma quantidade positiva de vagas do mesmo tipo e recorte. Não aplicar filtro de matrículas positivas ao somar oferta e fluxos. Não apresentar a diferença de vagas e ingressantes como ociosidade, nem limitar razões a 100. Sinalizar excedentes e bases inconsistentes.
- Manter fora da oferta municipal EaD os campos de vagas, inscrições e número de cursos. Não confundir município de oferta com residência. Uma linha ausente não comprova ausência de oferta.
- Tratar o ensino médio como contexto educacional. Não estimar procura universitária, concluintes ou demanda reprimida por divisão por três. Técnico integrado e tempo integral podem se sobrepor. Não somar essas parcelas.
- Comparar anos apenas quando houver recortes equivalentes. Alteração de nome de IES ou de rótulo CINE exige verificar os códigos e o conteúdo. Não comparar diretamente o mesmo nome sem essa conferência.
- Exibir ano, fonte, universo, cobertura e indisponibilidades. Aplicar a proteção R.17 antes de qualquer publicação e verificar se filtros permitem deduzir valores suprimidos. Usar a referência histórica de 14 municípios do núcleo até revisão conjunta.

## Integração

Usar o mesmo lote no Spark e no dbt. Preservar ano, código e nome original do CINE e exigir equivalência validada antes de comparar séries. Agregar o Escolar por município e ano antes de juntar à população em `fact_contexto_educacional`. Avaliar se a cobertura altera a composição ou a ordem do ranking após cada filtro. Suspender as posições incertas. Uma razão sem vagas válidas fica nula e o alerta acompanha os agregados afetados.

## Cálculos por recorte

Somar os componentes após filtrar ano, território e dimensões compatíveis. Para toda razão, exigir cobertura compatível e denominador positivo. Distinguir as ausências segundo [P-07](decisoes.md).

| Grupo | Cálculo | Conferência |
|---|---|---|
| A | Participação = 100 × matrículas da IES / matrículas totais. CR4 e CR10 somam as participações das maiores. Sede externa usa as matrículas das IES sediadas fora da RMC no numerador. | Recontagem por código de IES. Ranking geral pendente de revisão de cobertura |
| B | 100 × ingressantes da categoria / ingressantes totais | Conferir separadamente a soma das faixas etárias e das origens escolares |
| C | Inscrições / vagas do mesmo tipo ou turno. 100 × ingressantes do tipo / vagas do tipo. Percentual noturno = 100 × vagas noturnas / vagas totais | Conferir totais presenciais com a Sinopse e aberturas com o cadastro |
| D | 100 × matrículas da categoria / total de matrículas do universo correspondente | Reconciliar cada distribuição com o total, incluindo categorias sem identificação |
| E | Matrículas declaradas / turmas do médio. 100 × matrículas da categoria / matrículas declaradas | Conferir redes, escolas ativas, ausências e disponibilidade de cada campo por ano |
| População | 1.000 × vagas presenciais / população do mesmo ano e território, total ou de 18 a 24 anos | Validar 29 municípios e, para jovens, sete idades por município |

A auditoria gera um subconjunto regional dessas métricas. O [catálogo](data_catalog.md) informa fontes e limites. Antes da publicação, vincular cada resultado à edição e ao lote de origem, versão do cálculo, fórmula, unidade, recorte, cobertura e teste. Bloquear indicadores sensíveis sem base válida conhecida. Aplicar R.17 com limiar 10, supressão complementar e testes de dedução por filtros e totais.
