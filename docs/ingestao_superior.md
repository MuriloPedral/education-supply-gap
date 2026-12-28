# Ingestão do Censo Superior

Na raiz do repositório, com Python 3.12 e o ambiente virtual ativo, execute no PowerShell

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p test_download.py -v
python -m src.ingestion.download --fonte censo_superior --anos 2024
python -m src.ingestion.download --fonte censo_superior
```

O último comando processa 2017 a 2024. Reserve cerca de 2,6 GB para os oito ZIPs e 16 CSVs, mais espaço temporário para reprocessamentos. A extração preserva o conteúdo nacional. O recorte da RMC ocorre depois.

## Como conferir uma execução

- Confira o lote e o resultado por ano no terminal. O downloader confere o SHA-256 do ZIP com [a auditoria](../scripts/semana2/hashes.txt) antes de extrair. Se o Inep republicar uma edição, investigue a diferença com a equipe antes de atualizar o hash.
- A repetição verifica o ZIP local e os arquivos extraídos. CSV ausente ou alterado é recuperado do ZIP válido. Use `--force` para baixar novamente. As transferências têm até três tentativas.
- O extrator rejeita caminhos absolutos, travessia de diretórios e links simbólicos no ZIP. Seleciona somente os arquivos esperados no [catálogo](../config/sources.yml), com limites de 2 GiB por ZIP e 8 GiB para o conjunto selecionado.
- Em caso de erro, o comando para no ano afetado. Confira `data/raw/censo_superior/_execucoes/<lote>_<ano>.json` e repita o comando após corrigir o problema. A falha de validação não substitui a entrada anterior do manifesto.

## Leitura pela Bronze

O arquivo `data/raw/censo_superior/_manifest.json` é um objeto indexado pelo ano em texto. Cada entrada identifica a última execução válida para aquele ano, com lote, URL, data do download, tamanho, hash e arquivos extraídos. O caminho do ZIP é relativo à pasta da fonte. Os CSVs ficam ao lado dele, em `<ano>/<sha256>/`. Use o manifesto para selecionar a edição correta, pois revisões antigas podem coexistir.

```python
import json
from src.utils.config import data_path

root = data_path("raw", "censo_superior")
manifest = json.loads((root / "_manifest.json").read_text(encoding="utf-8"))
entry = manifest["2024"]
folder = (root / entry["arquivo"]).parent
cursos = folder / entry["arquivos"]["cursos"]["arquivo"]
ies = folder / entry["arquivos"]["ies"]["arquivo"]
```

Leia cada ano separadamente, com delimitador `;` e codificação ISO-8859-1. Nos arquivos conferidos, cursos têm 200 colunas em 2017–2022, 202 em 2023 e 223 em 2024. IES têm 81 ou 84. Preserve as colunas por nome e os identificadores como texto.

## Integração das demais fontes

A opção `--todas` inclui as três fontes ZIP de `sources`, sem as APIs de `referencias`. O Censo Escolar usa a chave `escolas` e os anexos ODS da Sinopse usam `8.2` e `8.3`. A validação real desta entrega cobre o Superior. Para as outras duas fontes há testes com arquivos sintéticos.

Os [scripts de auditoria](../scripts/semana2/README.md) localizam a edição no manifesto usando os nomes de referência de `prefixo_auditoria` e `zip_2024`. Com `RADAR_ZIPS` definido, usam exclusivamente a pasta plana indicada. Sem a variável e sem entrada para a edição, procuram o ZIP histórico em `data/raw/semana2/`. Para conferir só o Superior, instale também `scripts/semana2/requirements.txt` e execute `python scripts/semana2/superior.py`. A auditoria completa exige as três fontes ZIP.
