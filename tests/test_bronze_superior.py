"""Testes da Bronze do Superior com ZIPs temporários e sem acesso à rede."""

import csv
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from src.ingestion import bronze_superior as sup


class BronzeSuperior(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name) / "raw"
        self.raw.mkdir()
        self.bronze = Path(tmp.name) / "bronze"
        self.manifest = self.bronze / "_manifest.json"
        self.cfg = yaml.safe_load((sup.ROOT / "config/sources.yml").read_text(encoding="utf8"))[
            "sources"][sup.SOURCE]
        self.entries, self.hashes = {}, {}
        mock = patch.object(sup, "audit_hash", side_effect=lambda cfg, year: self.hashes[year])
        mock.start()
        self.addCleanup(mock.stop)

    def fixture(self, year, problem=None):
        ies = "CADASTRO_IES" if year <= 2021 else "ED_SUP_IES"
        names = {"ies": f"MICRODADOS_{ies}_{year}.CSV",
                 "cursos": f"MICRODADOS_CADASTRO_CURSOS_{year}.CSV"}
        archive = self.raw / "origem.zip"
        with ZipFile(archive, "w") as z:
            for role, name in names.items():
                fields = sorted(sup.REQUIRED[role])
                if role == "cursos":
                    fields += ["CO_CINE_ROTULO2" if year == 2020 else "CO_CINE_ROTULO"]
                    if problem == "cine":
                        fields.pop()
                    if problem == "duplicada":
                        fields.append("CO_CURSO")
                values = dict(NU_ANO_CENSO=str(year), CO_CURSO="00023", CO_IES="00001",
                              CO_MUNICIPIO="1100015", QT_ING="0", NO_IES='Instituição; "João"',
                              CO_CINE_ROTULO2="0012", CO_CINE_ROTULO="0013")
                if role == "ies" and problem == "ano":
                    values["NU_ANO_CENSO"] = "1999"
                text = io.StringIO()
                writer = csv.writer(text, delimiter=";")
                writer.writerow(fields)
                row = [values.get(field, "") for field in fields]
                if role == "ies" and problem == "largura":
                    row.append("extra")
                if role != "ies" or problem != "vazio":
                    writer.writerow(row)
                z.writestr("dados/" + name, text.getvalue().encode("latin1"))
        digest = self.hashes[year] = sup.sha256(archive)
        folder = self.raw / str(year) / digest
        folder.mkdir(parents=True, exist_ok=True)
        archive = archive.replace(folder / f"censo_superior_{year}.zip")
        entry = dict(ano=year, fonte=sup.SOURCE, sha256=digest, lote="r1", status="baixado",
                     arquivo=archive.relative_to(self.raw).as_posix(), bytes=archive.stat().st_size,
                     arquivos={})
        with ZipFile(archive) as z:
            for role, name in names.items():
                path = folder / name
                path.write_bytes(z.read("dados/" + name))
                entry["arquivos"][role] = dict(arquivo=name, membro="dados/" + name,
                                               bytes=path.stat().st_size, sha256=sup.sha256(path))
        self.entries[str(year)] = entry
        return folder

    def run_years(self, *years):
        (self.raw / "_manifest.json").write_text(json.dumps(self.entries), encoding="utf8")
        return sup.ingest(self.raw, self.bronze, self.cfg, years)

    def test_preserva_valores_e_layout_de_cada_ano(self):
        for year in (2017, 2020, 2024):
            self.fixture(year)
        active = self.run_years(2017, 2020, 2024)
        for year, pair in active.items():
            self.assertEqual(pair["cursos"]["lote"], pair["ies"]["lote"])
            for role, item in pair.items():
                table = pq.read_table(self.bronze / item["arquivo"])
                self.assertTrue(all(pa.types.is_string(f.type) for f in table.schema))
                row, = table.to_pylist()
                self.assertEqual(row["CO_IES"], "00001")
                self.assertEqual(row["_ano_arquivo"], year)
                self.assertEqual(row["_lote_raw"], "r1")
                self.assertEqual(row["_sha256_csv"], item["sha256_csv"])
                self.assertEqual(row["_lote"], item["lote"])
                if role == "ies":
                    self.assertEqual(row["NO_IES"], 'Instituição; "João"')
                else:
                    self.assertEqual(row["CO_MUNICIPIO"], "1100015")
                    self.assertEqual(row["QT_ING"], "0")
                    self.assertEqual(row["QT_MAT"], "")
                    self.assertEqual(row["CO_CURSO"], "00023")
                    self.assertEqual(row.get("CO_CINE_ROTULO2" if year == "2020"
                                             else "CO_CINE_ROTULO"), "0012" if year == "2020" else "0013")

    def test_reuso_e_reparo_do_par_sem_mudar_outro_ano(self):
        self.fixture(2017)
        self.fixture(2024)
        original = self.run_years(2017, 2024)
        self.entries["2024"]["lote"] = "outra-conferencia"
        self.assertEqual(self.run_years(2024, 2024), original)
        self.assertEqual(len(list(self.bronze.rglob("*.parquet"))), 4)
        (self.bronze / original["2024"]["ies"]["arquivo"]).write_bytes(b"erro")
        after = self.run_years(2024)
        self.assertEqual(original["2017"], after["2017"])
        for role in ("cursos", "ies"):
            self.assertNotEqual(original["2024"][role]["lote"], after["2024"][role]["lote"])
            self.assertEqual(after["2024"][role]["lote_raw"], "outra-conferencia")
        self.assertEqual(self.run_years(2024), after)

    def test_falha_na_ultima_ies_mantem_manifesto_anterior(self):
        self.fixture(2017)
        self.run_years(2017)
        before = self.manifest.read_bytes()
        self.fixture(2020)
        self.fixture(2024, "ano")
        with self.assertRaisesRegex(ValueError, "Ano divergente"):
            self.run_years(2020, 2024)
        self.assertEqual(self.manifest.read_bytes(), before)

    def test_esquema_invalido(self):
        for problem in ("duplicada", "cine", "vazio", "largura"):
            with self.subTest(problem=problem):
                self.fixture(2020, problem)
                with self.assertRaises(ValueError):
                    self.run_years(2020)
                self.assertFalse(self.manifest.exists())

    def test_zip_adulterado(self):
        self.fixture(2024)
        (self.raw / self.entries["2024"]["arquivo"]).write_bytes(b"erro")
        with self.assertRaisesRegex(ValueError, "ZIP"):
            self.run_years(2024)

    def test_csv_adulterado_mesmo_com_manifesto_modificado(self):
        folder = self.fixture(2024)
        item = self.entries["2024"]["arquivos"]["ies"]
        path = folder / item["arquivo"]
        path.write_bytes(path.read_bytes().replace(b"00001", b"00002"))
        item["sha256"] = sup.sha256(path)
        with self.assertRaisesRegex(ValueError, "diverge do ZIP"):
            self.run_years(2024)

    def test_manifesto_com_caminho_inseguro_ou_ies_ausente(self):
        self.fixture(2024)
        files = self.entries["2024"]["arquivos"]
        files["ies"]["arquivo"] = "../fora.csv"
        with self.assertRaisesRegex(ValueError, "CSV"):
            self.run_years(2024)
        del files["ies"]
        with self.assertRaisesRegex(ValueError, "manifesto"):
            self.run_years(2024)

    def test_ano_fora_do_recorte(self):
        with patch("sys.argv", ["bronze_superior", "--anos", "2024", "2025"]), \
                patch.object(sup, "ingest") as ingest, patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit):
                sup.main()
            ingest.assert_not_called()


if __name__ == "__main__":
    unittest.main()
