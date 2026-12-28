# Bronze do Censo Superior

A Bronze mantém a cobertura nacional de 2017 a 2024. Cursos e instituições de educação superior (IES) ficam em tabelas separadas. Os campos originais ficam como texto para preservar códigos e zeros à esquerda. O filtro da RMC, a padronização e os cruzamentos ficam para a Silver. Em 2020, a coluna de cursos mantém o nome original `CO_CINE_ROTULO2`.

## Como executar

Na raiz do projeto, com o ambiente virtual Python 3.12 ativo, instale as dependências. Se a RAW já estiver completa, pule o download.

```powershell
python -m pip install -r requirements.txt -r scripts/semana2/requirements.txt
python -m src.ingestion.download --fonte censo_superior
```

Para testar duas edições, use `python -m src.ingestion.bronze_superior --anos 2020 2024`. Para gerar e conferir a série completa, execute os comandos abaixo.

```powershell
python -m src.ingestion.bronze_superior
python scripts/semana2/conferir_superior.py
python -m unittest discover -s tests
python scripts/semana2/test_regras.py
```

## Como consumir o lote ativo

Leia `data/bronze/censo_superior/_manifest.json` pela chave do ano e depois por `cursos` ou `ies`. Use o caminho relativo de `arquivo` a partir da pasta do manifesto.

```python
import json
from pathlib import Path
import pyarrow.parquet as pq

base = Path("data/bronze/censo_superior")
ativo = json.loads((base / "_manifest.json").read_text(encoding="utf-8"))
for tabela in ("cursos", "ies"):
    entrada = ativo["2024"][tabela]
    arquivo = pq.ParquetFile(base / entrada["arquivo"])
    print(tabela, entrada["lote"], arquivo.metadata.num_rows)
```

Cada par anual compartilha um lote. A ingestão verifica o ZIP e os CSVs antes de publicar. Uma nova execução reutiliza pares válidos. Se um Parquet estiver corrompido, a execução reconstrói o par daquele ano. O manifesto só muda após o sucesso de todos os anos pedidos. Em caso de falha, corrija a entrada indicada e repita o comando. Evite listar todos os Parquets da pasta, pois lotes anteriores ou incompletos podem permanecer no disco.

## Conferência da Semana 2

A auditoria independente reconta as linhas dos CSVs e verifica cabeçalhos, tipos, hashes, campos de identificação e metadados de origem. As contagens representam registros anuais, sem deduplicação.

| Ano | Cursos | IES |
| --- | ---: | ---: |
| 2017 | 119.798 | 2.448 |
| 2018 | 182.892 | 2.537 |
| 2019 | 253.139 | 2.608 |
| 2020 | 344.691 | 2.457 |
| 2021 | 444.786 | 2.574 |
| 2022 | 573.019 | 2.595 |
| 2023 | 671.610 | 2.580 |
| 2024 | 720.349 | 2.561 |
| **Total** | **3.310.284** | **20.360** |

A segunda execução completa reutilizou os 16 Parquets e preservou o conteúdo do manifesto. Os dados gerados permanecem locais.
