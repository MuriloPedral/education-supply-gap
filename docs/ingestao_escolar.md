# Bronze do Censo Escolar

A tabela `censo_escolar_escolas` preserva escolas de todo o Brasil e todas as colunas de cada edição de 2017 a 2024. A seleção dos 29 municípios e a conversão de tipos ficam para a Silver.

## Executar

Na raiz do projeto, com Python 3.12 em ambiente virtual, instale as dependências e rode os testes sintéticos sem consultar o Inep.

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p test_bronze_escolar.py -v
```

O downloader [configurado no catálogo](../config/sources.yml) baixa as edições ausentes ou reutiliza ZIPs válidos. Ele registra o ZIP e o CSV extraído no manifesto de origem. Se esse manifesto já existe e os arquivos estão íntegros, basta executar o segundo comando, que trabalha offline.

```powershell
python -m src.ingestion.download --fonte censo_escolar_escolas
python -m src.ingestion.bronze_escolar
```

Para selecionar edições, acrescente `--anos 2023 2024` a ambos os comandos. A variável `RADAR_ZIPS` atende aos scripts de auditoria e não altera a origem da Bronze.

## Origem e integridade

O leitor usa `data/raw/censo_escolar/_manifest.json`. Cada chave anual aponta para o ZIP em `arquivo` e para o CSV em `arquivos.escolas.arquivo`, ao lado do ZIP. Confere fonte, ano, caminho, tamanho e SHA-256 dos dois arquivos. O ZIP também precisa corresponder aos [hashes da auditoria](../scripts/semana2/hashes.txt).

O processamento lê o CSV Latin-1 em blocos, com o separador do catálogo. Campos originais permanecem strings, inclusive códigos com zeros à esquerda. Uma célula vazia continua vazia e o texto `0` permanece distinto. O leitor rejeita cabeçalhos duplicados, ausência de campos essenciais, larguras incompatíveis, anos divergentes e edições sem linhas. Confere o esquema e o número de registros gravados em Parquet contra os registros lidos do CSV. Uma falha interrompe a carga inteira solicitada.

## Consumir o lote ativo

Leia `data/bronze/censo_escolar_escolas/_manifest.json` uma vez por execução. Para cada ano em texto, resolva `arquivo` em relação à pasta do manifesto. Leia cada edição separadamente pois as colunas variam. Evite buscar todos os Parquets por padrão de nome. Versões antigas ou de uma execução interrompida podem coexistir no disco.

Cada linha preserva a origem em `_fonte`, `_ano_arquivo`, `_arquivo` (CSV relativo à raiz da fonte), `_sha256_zip`, `_sha256_csv`, `_lote_raw`, `_lote` (Bronze) e `_ingerido_em` (UTC). O manifesto também registra o hash do Parquet, a quantidade de `linhas`, `colunas_origem` e `rejeitadas`. Um lote publicado tem zero rejeições.

O manifesto só é substituído após todas as edições solicitadas passarem nas validações. Repetir a carga com o mesmo CSV e o mesmo Parquet íntegro preserva a referência e os lotes originais. Um Parquet alterado é reconstruído em outro caminho. Os anos fora da seleção conservam suas referências.

## Campos para a Silver

Conferir a chave candidata `NU_ANO_CENSO` × `CO_ENTIDADE`. Usar `CO_MUNICIPIO` da escola, `TP_SITUACAO_FUNCIONAMENTO`, `TP_DEPENDENCIA`, `TP_LOCALIZACAO`, `IN_MED`, `QT_MAT_MED`, `QT_TUR_MED` e `QT_MAT_MED_INT`. Manter a cobertura das escolas ativas sem total declarado. Restringir técnico integrado (`QT_MAT_MED_CT`) e séries a 2023–2024. Ver [grupo E](metricas.md) e [decisões da Semana 2](decisoes.md).
