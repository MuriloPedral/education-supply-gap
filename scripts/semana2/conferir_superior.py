"""Recontagem independente da Bronze nacional do Superior, sem consultar a rede."""

import csv
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from caminhos import RAW, ROOT, ler_yaml
from conferir_integracoes import manifesto, verificar


def conferir_tabela(pasta, bronze, origem, destino, papel, ano, cfg):
    item = origem["arquivos"][papel]
    entrada = verificar(pasta, item)
    saida = verificar(bronze, destino)
    if (destino["fonte"] != "censo_superior" or destino["ano"] != int(ano)
            or destino["rejeitadas"] != 0 or destino["sha256_csv"] != item["sha256"]
            or destino["sha256_zip"] != origem["sha256"]):
        raise ValueError(f"Manifestos divergentes em {ano}, {papel}")
    meta = dict(_fonte="censo_superior", _ano_arquivo=ano,
                _arquivo=(Path(origem["arquivo"]).parent / item["arquivo"]).as_posix(),
                _sha256_zip=origem["sha256"], _sha256_csv=item["sha256"],
                _lote_raw=destino["lote_raw"], _lote=destino["lote"],
                _ingerido_em=destino["ingerido_em"])
    with entrada.open(encoding=cfg["encoding"], newline="") as stream, pq.ParquetFile(saida) as pqfile:
        leitor = csv.reader(stream, delimiter=cfg["sep"], strict=True)
        nomes = next(leitor)
        if (pqfile.schema_arrow.names != nomes + list(meta)
                or not all(pa.types.is_string(c.type) for c in pqfile.schema_arrow)
                or len(nomes) != destino["colunas_origem"]):
            raise ValueError(f"Esquema divergente em {ano}, {papel}")
        chaves = ["NU_ANO_CENSO", "CO_IES"]
        if papel == "cursos":
            chaves += ["CO_CURSO", "CO_CINE_ROTULO2" if ano == "2020" else "CO_CINE_ROTULO"]
        else:
            chaves += ["NO_IES"]
        indices = [nomes.index(c) for c in chaves]
        total = 0
        for bloco in pqfile.iter_batches(columns=chaves + list(meta), batch_size=16384):
            for nome, valor in meta.items():
                if not pc.all(pc.equal(bloco.column(nome), valor)).as_py():
                    raise ValueError(f"Metadado divergente em {ano}, {papel}, {nome}")
            for valores in zip(*(bloco.column(c).to_pylist() for c in chaves)):
                linha = next(leitor, None)
                total += 1
                if (linha is None or len(linha) != len(nomes) or valores[0] != ano
                        or valores != tuple(linha[i] for i in indices)):
                    raise ValueError(f"Divergência em {ano}, {papel}, registro {total}")
        if not total or next(leitor, None) is not None or total != destino["linhas"]:
            raise ValueError(f"Contagens divergentes em {ano}, {papel}")
        return total


def main():
    cfg = ler_yaml("sources.yml")["sources"]["censo_superior"]
    raw = RAW / cfg["destino"]
    bronze = ROOT / ler_yaml("settings.yml")["paths"]["bronze"] / "censo_superior"
    entradas, saidas = manifesto(raw), manifesto(bronze)
    if set(saidas) != set(map(str, cfg["anos"])):
        raise ValueError("Esperadas todas as edições do catálogo na Bronze do Superior")
    totais = {"cursos": 0, "ies": 0}
    for ano, par in sorted(saidas.items()):
        if set(par) != set(totais) or par["cursos"]["lote"] != par["ies"]["lote"]:
            raise ValueError(f"Par de tabelas incompleto ou com lotes distintos em {ano}")
        pasta = verificar(raw, entradas[ano]).parent
        for papel in totais:
            linhas = conferir_tabela(pasta, bronze, entradas[ano], par[papel], papel, ano, cfg)
            totais[papel] += linhas
            print(ano, papel, linhas, "OK", flush=True)
    print(totais)


if __name__ == "__main__":
    main()
