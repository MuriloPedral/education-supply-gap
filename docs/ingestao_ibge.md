# População municipal do IBGE

Na raiz do projeto, com Python 3.12 e as dependências de `requirements.txt`, execute este conector separadamente dos ZIPs do Inep. A opção `--todas` do downloader cobre apenas os ZIPs.

```powershell
python -m unittest discover -s tests -p test_ibge_sidra.py -v
python -m src.ingestion.ibge_sidra
```

Os testes usam respostas sintéticas. A primeira execução do conector requer internet. As seguintes conferem os arquivos locais e recalculam a cobertura sem consultar a API. Use `--force` para consultar o IBGE novamente, por exemplo após uma revisão das estimativas. Se uma consulta ou validação falhar, o manifesto ativo continua apontando para o último lote válido.

## Entradas e cobertura

O [catálogo de fontes](../config/sources.yml) fornece as URLs e os parâmetros. O conector verifica a presença das 27 UFs no cadastro nacional e confere os códigos e nomes dos [29 municípios da RMC](../config/municipios_rmc.csv). O cadastro é o retorno da API na data da consulta. A malha geográfica de 2024 é uma entrada separada.

| Anos | Tabela e variável | Uso |
|---|---|---|
| 2017–2021 e 2024 | 6579, variável 9324 | 174 estimativas municipais de população total |
| 2022 | 9514, variável 93 | 29 totais e 203 observações por idade, de 18 a 24 anos |
| 2023 | Sem cobertura nas tabelas selecionadas | Preservar as 29 chaves com denominadores ausentes |

As 232 combinações de ano e município produzem 203 totais e 29 valores de população jovem. Em 2022, somar as sete idades com sexo e forma de declaração da idade no total. Divergência de variável, recorte, município ou período, valor inválido, falta ou duplicação de observações impede a ativação do lote.

## Saídas locais

- `data/raw/ibge/_manifest.json` identifica o lote ativo. Os caminhos em `arquivos` são relativos a `data/raw/ibge/`. A subpasta do lote contém os JSON originais de municípios, estimativas e Censo e uma cópia do manifesto com URLs, tamanhos, hashes SHA-256 e data de coleta.
- `data/auditoria/ibge/<lote>.csv` é a conferência municipal da ingestão. O campo `cobertura.arquivo` é relativo a `data/auditoria/ibge/`. Leia `co_municipio` como texto. Campos vazios representam nulos. `ano` é a chave da série e `ano_referencia` só aparece quando há observação. Os indicadores de cobertura separam a disponibilidade do total e da faixa jovem.
- Antes da Silver, compare as somas anuais com a [referência regional](../scripts/semana2/populacao.csv) e investigue eventuais revisões do IBGE. O CSV de auditoria não substitui o modelo final da Silver.
