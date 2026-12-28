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

### Como reproduzir a conferência do Superior

Com Python 3.12 e ambiente virtual ativo, execute na raiz do projeto.

```powershell
python -m pip install -r requirements.txt -r scripts/semana2/requirements.txt
python -m unittest discover -s tests -p test_download.py -v
python scripts/semana2/test_regras.py
python -m src.ingestion.download --fonte censo_superior --anos 2024
python scripts/semana2/superior.py 2024
```

## Situação após a integração dos PRs #10 e #13

A `develop` contém a ingestão do Superior, a [Bronze do Escolar](ingestao_escolar.md), o [conector do IBGE](ingestao_ibge.md) e a leitura dos anexos ODS da Sinopse. A [auditoria](../scripts/semana2/README.md) descreve a execução integrada. A Bronze de cursos e IES continua pendente. A conferência dos ZIPs por si só não conclui essa etapa.

## O que a dupla revisa antes da Silver

A [proposta v1.1](contrato_dados_v1_1.md) incorpora os oito pontos da revisão do João. Murilo propõe substituir `fact_demanda` por `fact_contexto_educacional`. A mudança afeta os modelos futuros, sem migração de tabelas existentes.

1. **CINE** · Usar ano e código, preservar o nome original e condicionar comparações à equivalência validada.
2. **Ranking** · Conferir a unicidade anual da IES, reconciliar matrículas por modalidade e reavaliar as lacunas depois de cada filtro.
3. **Vagas** · Manter nulas as razões sem denominador positivo e propagar alertas por turno e tipo.
4. **Escolar** · Medir a cobertura municipal por ano. Tempo integral desde 2017, técnico integrado e séries em 2023–2024.
5. **IBGE** · Exigir 232 chaves, 203 totais e 29 valores de 18–24 anos. Conservar a chave de 2023 com referência e medidas nulas.
6. **Campos A–E** · Acordar agora a interface lógica. Agregar escolas antes da junção municipal com população. Implementar a Silver na Semana 3 e a Gold e o warehouse na Semana 4.
7. **Lotes** · Registrar os caminhos, edições, versões e hashes das entradas, inclusive das referências usadas.
8. **Privacidade** · Exigir base válida por indicador sensível, limiar 10 e proteção complementar contra dedução.

## Próximas entregas

- **Murilo** implementa a Bronze do Superior para cursos e IES, com reconciliação por ano e testes de reprocessamento.
- **João** revisa a nova proposta no [PR #12](https://github.com/MuriloPedral/education-supply-gap/pull/12) e verifica as exigências sobre o Escolar, a população e o dbt.
- **Ambos** registram o aceite na [Issue #11](https://github.com/MuriloPedral/education-supply-gap/issues/11) antes da Silver e conferem os resultados do lote integrado. A escolha dos gráficos continua na Semana 8.
