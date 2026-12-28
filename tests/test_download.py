"""Testes locais de ingestão, sem rede nem microdados."""

import io
import json
import shutil
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile, ZipInfo

import yaml

from src.ingestion import download

COURSES = "dados/MICRODADOS_CADASTRO_CURSOS_2024.CSV"
IES = "dados/MICRODADOS_ED_SUP_IES_2024.CSV"
SOURCES = yaml.safe_load((download.ROOT / "config/sources.yml").read_text(encoding="utf8"))["sources"]


class DownloadTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.cfg = SOURCES["censo_superior"]
        self.zip = self.root / "fixture.zip"
        self.raw = self.root / "raw"
        self.create_zip(COURSES, IES, "anexos/ignorar.txt")

    def create_zip(self, *names):
        with ZipFile(self.zip, "w") as archive:
            for name in names:
                archive.writestr(name, b"NU_ANO_CENSO;CO_IES\n2024;001\n")

    def run_batch(self, batch, force=False):
        return download.fetch("censo_superior", self.cfg, 2024, self.raw, batch, force)

    def test_reuse_force_and_recovery(self):
        def copy_fixture(url, target):
            shutil.copyfile(self.zip, target)

        digest = download.sha256(self.zip)
        with patch.object(download, "audit_hash", return_value=digest), \
                patch.object(download, "download_file", side_effect=copy_fixture) as fetch:
            first = self.run_batch("a")
            archive = self.raw / first["arquivo"]
            self.assertEqual(set(first["arquivos"]), {"cursos", "ies"})
            self.assertEqual(len(list(archive.parent.iterdir())), 3)
            courses = archive.parent / first["arquivos"]["cursos"]["arquivo"]
            with patch.object(download.shutil, "copyfileobj", side_effect=AssertionError):
                second = self.run_batch("b")
            courses.write_bytes(b"x" * courses.stat().st_size)
            self.run_batch("repair")
            self.assertEqual(download.sha256(courses), first["arquivos"]["cursos"]["sha256"])
            self.assertEqual(second["status"], "reutilizado")
            self.assertEqual(first["baixado_em"], second["baixado_em"])
            self.assertEqual(fetch.call_count, 1)
            archive.write_bytes(b"incompleto")
            self.assertEqual(self.run_batch("c")["status"], "baixado")
            self.assertEqual(download.sha256(archive), digest)
            self.run_batch("d", force=True)
            self.assertEqual(fetch.call_count, 3)
            manifest = self.raw / "_manifest.json"
            before = manifest.read_bytes()
            self.zip.write_bytes(b"outra edicao")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.run_batch("e", force=True)
            self.assertEqual(manifest.read_bytes(), before)
            self.assertEqual(download.sha256(archive), digest)
            log = self.raw / "_execucoes/e_2024.json"
            self.assertEqual(json.loads(log.read_text(encoding="utf8"))["status"], "falha")

    def test_invalid_members(self):
        link = ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for name in ("../fora", r"..\fora", "/absoluto", r"C:\fora", link,
                     "extra/" + IES, IES.replace("2024", "2023")):
            with self.subTest(name=name):
                self.create_zip(COURSES, IES, name)
                with self.assertRaises(ValueError):
                    download.extract_files(self.zip, self.cfg, 2024, self.root)
                self.assertEqual(list(self.root.iterdir()), [self.zip])

    def test_missing_file_and_size_limit(self):
        self.create_zip(COURSES)
        with self.assertRaises(ValueError):
            download.extract_files(self.zip, self.cfg, 2024, self.root)
        self.create_zip(COURSES, IES)
        with patch.object(download, "MAX_EXTRACTED", 1), self.assertRaises(ValueError):
            download.extract_files(self.zip, self.cfg, 2024, self.root)

    def test_broken_zip(self):
        self.zip.write_bytes(b"invalid")
        with self.assertRaises(BadZipFile):
            download.extract_files(self.zip, self.cfg, 2024, self.root)

    def test_catalog(self):
        for cfg in SOURCES.values():
            for year in range(2017, 2025):
                self.assertEqual(len(download.audit_hash(cfg, year)), 64)
        self.create_zip("MICRODADOS_CADASTRO_CURSOS_2017.csv", "MICRODADOS_CADASTRO_IES_2017.csv")
        self.assertEqual(set(download.extract_files(self.zip, self.cfg, 2017, self.root)), {"cursos", "ies"})
        self.create_zip("microdados_ed_basica_2024.csv")
        school = download.extract_files(self.zip, SOURCES["censo_escolar_escolas"], 2024, self.root)
        self.assertEqual(set(school), {"escolas"})
        self.create_zip(*(f"tab_8_{n}_dados_gerais_por_curso_2024.ods" for n in (2, 3)))
        ods = download.extract_files(self.zip, SOURCES["sinopse_superior"], 2024, self.root)
        self.assertEqual(set(ods), {"8.2", "8.3"})

    def test_sinopse_real_com_prefixos(self):
        nomes = [f"anexo_{'I' * n}_tab_8_{n}_dados_gerais_por_curso_2017.ods"
                 for n in (1, 2, 3)]
        self.create_zip(*nomes)
        ods = download.extract_files(self.zip, SOURCES["sinopse_superior"], 2017, self.root)
        self.assertEqual({k: v["arquivo"] for k, v in ods.items()},
                         {"8.2": nomes[1], "8.3": nomes[2]})

    @patch.object(download.time, "sleep")
    @patch.object(download, "urlopen")
    def test_retry_after_incomplete_transfer(self, request, sleep):
        url = "https://example.org/dados.zip"
        responses = [io.BytesIO(b"abc"), io.BytesIO(b"abcdef")]
        for response in responses:
            response.status = 200
            response.headers = {"Content-Length": "6"}
            response.url = url
        request.side_effect = [TimeoutError(), *responses]
        download.download_file(url, self.zip)
        self.assertEqual(self.zip.read_bytes(), b"abcdef")
        self.assertEqual(sleep.call_count, 2)

    def test_all_sources_one_batch(self):
        result = dict(status="baixado", bytes=1, sha256="hash")
        with patch("sys.argv", ["download", "--todas", "--anos", "2024", "2024"]), \
                patch.object(download, "fetch", return_value=result) as fetch, \
                patch("sys.stdout", io.StringIO()):
            download.main()
            calls = fetch.call_args_list
            self.assertEqual([call.args[0] for call in calls], list(SOURCES))
            self.assertEqual(len({call.args[4] for call in calls}), 1)

    def test_out_of_scope_before_download(self):
        with patch("sys.argv", ["download", "--fonte", "censo_superior", "--anos", "2024", "2025"]), \
                patch.object(download, "fetch") as fetch, patch("sys.stderr", io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                download.main()
            self.assertEqual(error.exception.code, 2)
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
