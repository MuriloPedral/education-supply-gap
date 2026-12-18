# Catálogo de fontes · 2017–2024

O [manifesto de fontes](../config/sources.yml) descreve os ZIPs anuais do Inep, os padrões de arquivos internos e as referências externas. A [auditoria](../scripts/semana2/README.md) usa os 29 códigos da [RMC](../config/municipios_rmc.csv) como texto. Manter a divisão histórica de 14 municípios no núcleo e 15 nos demais, anterior à revisão de 2025 da [AMEP](https://www.amep.pr.gov.br/Pagina/Sobre-RM-de-Curitiba).

## Graduação · grupos A a D

[Microdados do Censo Superior](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-da-educacao-superior). Ler os cadastros de cursos e instituições em CSV Latin-1 separado por ponto e vírgula. Vincular a sede por ano e `CO_IES`. Manter o município de oferta ou polo separado da sede.

No ZIP de 2024, ler `dados/MICRODADOS_CADASTRO_CURSOS_2024.CSV` com separador ponto e vírgula e leitura Latin-1. Conferir o Anexo I, aba `cadastro_cursos`. Selecionar `TP_NIVEL_ACADEMICO = 1` e validar a chave candidata `NU_ANO_CENSO`, `CO_IES`, `CO_CURSO`, `TP_MODALIDADE_ENSINO` e `CO_MUNICIPIO` dentro de cada dimensão regional. Preservar códigos como texto e remover aspas literais de CINE sem perder zeros à esquerda.

| Dimensão de 2024 | Tratamento |
|---|---|
| 1, presencial no Brasil | Modalidade 1. Cruzar município do local de oferta com a lista regional |
| 2, EaD no Brasil | Modalidade 2. Usar somente municípios identificados para as contagens regionalizáveis |
| 3, EaD nacional | Excluir da soma municipal. Número de cursos, vagas e inscritos EaD são indisponíveis no recorte municipal |
| 4, EaD no exterior | Excluir da RMC |

Ler `QT_ING`, `QT_MAT`, `QT_CONC` e, quando regionalizável, `QT_VG_TOTAL`. Uma linha municipal ausente não autoriza preencher zero. A Sinopse não contém a chave institucional nos anexos 8.2 e 8.3. O ranking depende dos microdados e da conferência da cobertura por modalidade.

Em 2020, normalizar `CO_CINE_ROTULO2` para `CO_CINE_ROTULO`. Validar equivalência antes de comparar cursos ao longo do tempo. Preservar o grau 0 de 2022 em categoria própria. Conferir as dimensões em cada edição.

[Sinopse da Educação Superior](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/sinopses-estatisticas/educacao-superior). Ler os anexos ODS 8.2 e 8.3 separadamente do fluxo CSV. Comparar por ano e modalidade nos níveis município e município × CINE. Usar matrículas, ingressantes e concluintes nas duas modalidades e vagas e inscrições no presencial. As duas fontes são do Inep e podem compartilhar erros.

## Ensino médio · grupo E

[Censo Escolar](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar). Usar o CSV da educação básica em Latin-1 separado por ponto e vírgula, com chave anual `CO_ENTIDADE` e município da escola. Verificar situação de funcionamento, `IN_MED`, `QT_MAT_MED`, `QT_TUR_MED`, rede e localização. Manter as escolas ativas sem total como lacuna de cobertura. Há observações nos 232 pares município × ano. Usar série cursada e técnico integrado apenas em 2023–2024.

## Denominadores · IBGE

| Fonte | Referência | Uso |
|---|---|---|
| [Estimativas 6579](https://sidra.ibge.gov.br/tabela/6579), variável 9324 | 2017–2021 e 2024 | População total municipal |
| [Censo 9514](https://sidra.ibge.gov.br/tabela/9514), variável 93 | 2022 | Total e idades de 18 a 24 anos, com 203 combinações município × idade |
| Ambas | 2023 | Sem denominador nas tabelas selecionadas |

Distinguir estimativa e censo na série. Ver [métricas](metricas.md) e [decisões](decisoes.md) para as restrições de cálculo e divulgação.
