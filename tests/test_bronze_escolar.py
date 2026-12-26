import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq

from src.ingestion import bronze_escolar as escolar


class BronzeEscolar(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name) / "raw"
        self.bronze = Path(temp.name) / "bronze"
        self.manifest = self.bronze / "_manifest.json"
        self.cfg = dict(destino="censo_escolar", sep=";", encoding="latin1",
                        arquivo_regex=r"(?i)microdados_ed_basica_[0-9]{4}[.]csv")
        self.entries = {}
        mock = patch.object(escolar, "audit_hash", side_effect=lambda cfg, y: self.entries[str(y)]["sha256"])
        mock.start()
        self.addCleanup(mock.stop)
        self.fixture(2024)

    def fixture(self, year, row_year=None, missing=False, malformed=False):
        fields = sorted(escolar.REQUIRED | {"NO_ENTIDADE", "QT_MAT_MED_CT", "QT_MAT_MED_PROP_3"})
        if missing:
            fields.remove("QT_MAT_MED")
        values = dict(NU_ANO_CENSO=str(row_year or year), CO_ENTIDADE="00012",
                      NO_ENTIDADE='"Escola João; Centro"', CO_MUNICIPIO="1100015", QT_TUR_MED="0")
        row = ";".join(values.get(name, "") for name in fields)
        content = (";".join(fields) + "\n" + row + (";extra" if malformed else "") + "\n").encode("latin1")
        name = f"microdados_ed_basica_{year}.CSV"
        self.raw.mkdir(exist_ok=True)
        temporary = self.raw / "origem.zip"
        with ZipFile(temporary, "w") as archive:
            archive.writestr(name, content)
        digest = escolar.sha256(temporary)
        folder = self.raw / str(year) / digest
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(content)
        zip_path = temporary.replace(folder / f"censo_escolar_{year}.zip")
        self.entries[str(year)] = dict(
            fonte=escolar.SOURCE, ano=year, lote="raw1", status="baixado", sha256=digest,
            bytes=zip_path.stat().st_size, arquivo=zip_path.relative_to(self.raw).as_posix(),
            arquivos={"escolas": dict(arquivo=name, bytes=len(content), sha256=escolar.sha256(path))})
        self.save()
        return path

    def save(self):
        (self.raw / "_manifest.json").write_text(json.dumps(self.entries), encoding="utf-8")

    def ingest(self, *years):
        return escolar.ingest(self.raw, self.bronze, self.cfg, years or [2024])

    def test_preserva_texto_nacional_vazios_e_metadados(self):
        result = self.ingest()["2024"]
        table = pq.read_table(self.bronze / result["arquivo"])
        self.assertEqual(table.num_rows, result["linhas"])
        self.assertTrue(all(pa.types.is_string(field.type) for field in table.schema))
        row, = table.to_pylist()
        self.assertEqual(row["NO_ENTIDADE"], "Escola João; Centro")
        self.assertEqual(row["CO_ENTIDADE"], "00012")
        self.assertEqual(row["CO_MUNICIPIO"], "1100015")
        self.assertEqual(row["QT_MAT_MED"], "")
        self.assertEqual(row["QT_TUR_MED"], "0")
        self.assertEqual(row["_sha256_csv"], result["sha256_csv"])
        self.assertEqual(row["_lote_raw"], "raw1")

    def test_reexecucao_e_recuperacao(self):
        first = self.ingest()
        self.assertEqual(first, self.ingest())
        self.assertEqual(len(list(self.bronze.rglob("*.parquet"))), 1)
        (self.bronze / first["2024"]["arquivo"]).write_bytes(b"falha")
        restored = self.ingest()["2024"]
        self.assertNotEqual(restored["lote"], first["2024"]["lote"])
        self.assertEqual(pq.read_metadata(self.bronze / restored["arquivo"]).num_rows, 1)

    def test_falha_posterior_preserva_manifesto(self):
        self.ingest()
        before = self.manifest.read_bytes()
        self.fixture(2019)
        self.fixture(2020, row_year=2021)
        with self.assertRaisesRegex(ValueError, "Ano divergente"):
            self.ingest(2019, 2020)
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_corrige_contagem_incompativel_no_manifesto(self):
        before = self.ingest()
        before["2024"]["linhas"] = 999
        self.manifest.write_text(json.dumps(before), encoding="utf-8")
        after = self.ingest()
        self.assertEqual(after["2024"]["linhas"], 1)
        self.assertNotEqual(before["2024"]["lote"], after["2024"]["lote"])

    def test_coluna_obrigatoria_ausente(self):
        self.fixture(2024, missing=True)
        with self.assertRaisesRegex(ValueError, "Cabeçalho"):
            self.ingest()
        self.assertFalse(self.manifest.exists())

    def test_largura_invalida(self):
        self.fixture(2024, malformed=True)
        with self.assertRaises(pa.ArrowInvalid):
            self.ingest()
        self.assertFalse(self.manifest.exists())

    def test_csv_alterado(self):
        path = self.fixture(2017)
        path.write_bytes(path.read_bytes().replace(b"00012", b"99999"))
        with self.assertRaisesRegex(ValueError, "CSV de escolas"):
            self.ingest(2017)

    def test_caminho_fora_da_edicao(self):
        self.entries["2024"]["arquivo"] = "../fora.zip"
        self.save()
        with self.assertRaisesRegex(ValueError, "manifesto"):
            self.ingest()


if __name__ == "__main__":
    unittest.main()
