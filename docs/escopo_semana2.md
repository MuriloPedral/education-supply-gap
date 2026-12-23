# Radar de Educação | O que mudou na Semana 2

**Para Murilo e João** · [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11) · [Fontes e decisões no PR #8](https://github.com/MuriloPedral/education-supply-gap/pull/8) · [Ingestão no PR #10](https://github.com/MuriloPedral/education-supply-gap/pull/10)

## O que muda na pergunta do projeto

O Radar compara matrículas, ingressantes, concluintes de graduação e oferta presencial entre municípios, modalidades e grupos de curso. As matrículas do ensino médio descrevem o contexto do município da escola. Os dados disponíveis não identificam intenção de ingresso, demanda reprimida nem a residência do estudante.

O recorte permanece nos 29 municípios da RMC, com a classificação histórica de 14 no núcleo e 15 nos demais. A janela passa a ser 2017–2024. A cobertura depende de cada indicador.

| Tema | Mudança em relação à Semana 1 | Consequência para o trabalho |
|---|---|---|
| Ensino médio | Sai a estimativa de concluintes por série ou divisão por três | Preservar matrículas, escolas, turmas e cobertura por município e ano. Retirar demanda por vaga |
| Graduação | Separar local de oferta, polo e sede | Excluir agregados nacionais e exterior dos totais municipais. Preservar o cadastro anual de IES |
| Vagas | Retirar a taxa genérica de ocupação | Calcular ingressantes por 100 vagas novas e por 100 remanescentes, separadamente e só no presencial |
| População | Usar o mesmo território e ano da métrica | Sem denominador em 2023 nas fontes selecionadas. A faixa de 18 a 24 anos está disponível apenas em 2022 |
| Concorrência | Recalcular participações depois dos filtros | Usar todas as IES do recorte no HHI de 0 a 10.000. Exigir ambas as modalidades para o Top 10 geral |
| Painel | Preservar dados A–E antes de escolher os gráficos | Escolha conjunta na Semana 8. Score e previsões dependem de validação temporal e não garantem oportunidade comercial |

## O que o PR #10 entrega ao João

A mudança implementada por Murilo é operacional. O downloader mantém o ZIP e separa cursos e instituições por ano e versão. Cada fonte tem um `_manifest.json` indexado pelo ano em texto. O campo `arquivo` é relativo à pasta da fonte. Os CSVs ficam ao lado do ZIP, identificados em `arquivos`. O lote e os hashes permitem conferir a edição.

A correção [4690864](https://github.com/MuriloPedral/education-supply-gap/commit/4690864071f34d4ae1ac9cdcec86dd4b57f73df8) permite aos scripts de auditoria localizar esses ZIPs. Para usar o manifesto, deixe `RADAR_ZIPS` sem definir. Se ela estiver definida, os scripts usam exclusivamente a pasta indicada pelo João. Sem a variável e sem uma entrada anual, procuram o nome antigo em `data/raw/semana2/`.

### Como reproduzir depois de incorporar o PR #10

Com Python 3.12 e ambiente virtual ativo, execute na raiz do projeto.

```powershell
python -m pip install -r requirements.txt -r scripts/semana2/requirements.txt
python -m unittest discover -s tests -p test_download.py -v
python scripts/semana2/test_regras.py
python -m src.ingestion.download --fonte censo_superior --anos 2024
python scripts/semana2/superior.py 2024
```

Murilo validou os oito ZIPs do Superior e os 16 CSVs de 2017–2024. Passaram 17 testes e a verificação de 192 definições de campos. A auditoria do Superior foi executada para as oito edições. A execução integrada com os 24 ZIPs e a reconciliação da Bronze continuam pendentes.

## Próximas entregas

1. **João** revisa o PR #10. Após o merge, integra o Censo Escolar e o IBGE. A Sinopse requer leitura dos anexos ODS 8.2 e 8.3. A consulta do IBGE segue um fluxo próprio, fora de `--todas`.
2. **Murilo** prepara a Bronze de cursos e IES em tabelas separadas. Confere contagens por edição, preservação dos códigos, versões e reprocessamento sem duplicação.
3. **Em dupla**, definir quem executa a conferência da Sinopse e comparar o lote integrado com as auditorias. Antes da Silver, registrar na Issue #11 os nomes, tipos, chaves, caminhos e regras de cobertura acordados. Conferir a retirada da proxy em todos os consumidores, inclusive dbt. A definição dos gráficos pode esperar.

O [contrato v1](https://github.com/MuriloPedral/education-supply-gap/blob/0b8fb75/docs/contrato_dados_v1.md) registra o acordo da Semana 1. A revisão proposta depende da confirmação de ambos. As referências metodológicas da Semana 2 estão nas [decisões](https://github.com/MuriloPedral/education-supply-gap/blob/0b8fb75/docs/decisoes.md), no [catálogo](https://github.com/MuriloPedral/education-supply-gap/blob/0b8fb75/docs/data_catalog.md) e nas [métricas](https://github.com/MuriloPedral/education-supply-gap/blob/0b8fb75/docs/metricas.md).
