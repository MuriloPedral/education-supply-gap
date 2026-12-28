"""Testes de integração sem chamadas externas."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.ingestion import ibge_sidra as ibge


def sample(names):
    places = [{"municipio-id": int(code), "municipio-nome": name} for code, name in names.items()]
    places.extend({"municipio-id": int(uf + "00001"), "municipio-nome": "Exemplo"}
                  for uf in ibge.UFS - {"41"})

    def group(age=None):
        categories = []
        if age:
            categories = [{"id": key, "categoria": {code: "exemplo"}}
                          for key, code in ((2, "6794"), (287, age), (286, "113635"))]
        years = (2022,) if age else ibge.ESTIMATES
        value = "2" if age in ibge.AGES else "100"
        return {"classificacoes": categories, "series": [
            {"localidade": {"id": city, "nivel": {"id": "N6"}}, "serie": {str(year): value for year in years}}
            for city in names
        ]}

    return {
        "municipios": places,
        "estimativas": [{"id": "9324", "unidade": "Pessoas", "resultados": [group()]}],
        "censo_demografico": [{"id": "93", "unidade": "Pessoas",
                               "resultados": [group("100362"), *map(group, ibge.AGES)]}],
    }


class Ibge(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "raw"
        self.audit = Path(folder.name) / "auditoria"
        self.names = ibge.municipalities()
        self.data = sample(self.names)
        urls = ibge.urls(self.names)

        def download(url, path):
            self.assertEqual(url, urls[path.stem])
            path.write_bytes(json.dumps(self.data[path.stem]).encode())

        mock = patch.object(ibge, "download_file", side_effect=download)
        self.download = mock.start()
        self.addCleanup(mock.stop)

    def test_lacunas_e_reuso(self):
        status, event = ibge.ingest(self.root, self.audit)
        self.assertEqual(status, "baixado")
        info = event["cobertura"]
        self.assertEqual((info["linhas"], info["totais"], info["jovens"]), (232, 203, 29))
        with (self.audit / info["arquivo"]).open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({(r["co_municipio"], r["ano"]) for r in rows}), 232)
        for row in rows:
            year = row["ano"]
            self.assertEqual(row["populacao_18_24"], "14" if year == "2022" else "")
            self.assertEqual(row["populacao"], "" if year == "2023" else "100")
            self.assertEqual(row["ano_referencia"], "" if year == "2023" else year)
        for name, item in event["arquivos"].items():
            self.assertEqual((self.root / item["arquivo"]).read_bytes(), json.dumps(self.data[name]).encode())
        self.assertEqual(ibge.ingest(self.root, self.audit), ("reutilizado", event))
        self.assertEqual(self.download.call_count, 3)

    def test_rejeita_duplicata(self):
        series = self.data["estimativas"][0]["resultados"][0]["series"]
        series.append(series[0])
        with self.assertRaises(ValueError):
            ibge.ingest(self.root, self.audit)
        self.assertFalse((self.root / "_manifest.json").exists())

    def test_rejeita_nome_divergente(self):
        self.data["municipios"][0]["municipio-nome"] = "Outro município"
        with self.assertRaises(ValueError):
            ibge.coverage(self.data, self.names)

    def test_rejeita_subgrupo(self):
        for key in ("estimativas", "censo_demografico"):
            with self.subTest(key=key):
                data = sample(self.names)
                group = data[key][0]["resultados"][0]
                group["classificacoes"].append({"id": "999", "categoria": {"1": "subgrupo"}})
                with self.assertRaisesRegex(ValueError, "Recorte"):
                    ibge.coverage(data, self.names)

    def test_rejeita_manifesto_inconsistente(self):
        _, event = ibge.ingest(self.root, self.audit)
        event["cobertura"]["totais"] = 232
        (self.root / "_manifest.json").write_text(json.dumps(event), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "manifesto"):
            ibge.ingest(self.root, self.audit)

    def test_rejeita_sinal_de_ausencia(self):
        self.data["estimativas"][0]["resultados"][0]["series"][0]["serie"]["2019"] = "-"
        with self.assertRaises(ValueError):
            ibge.coverage(self.data, self.names)

    def test_falha_preserva_lote(self):
        _, event = ibge.ingest(self.root, self.audit)
        self.data["censo_demografico"][0]["resultados"].pop()
        with self.assertRaises(ValueError):
            ibge.ingest(self.root, self.audit, force=True)
        self.assertEqual(ibge.ingest(self.root, self.audit), ("reutilizado", event))

    def test_rejeita_arquivo_adulterado(self):
        _, event = ibge.ingest(self.root, self.audit)
        (self.root / event["arquivos"]["municipios"]["arquivo"]).write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "Cache"):
            ibge.ingest(self.root, self.audit)


if __name__ == "__main__":
    unittest.main()
