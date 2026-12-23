"""Testes rápidos, sem ZIPs ou acesso à internet."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import caminhos

from consolidar import validar_populacao
from escolar_revisao_bcd import PADROES, validar_dicionarios
from revisar import ler


class Cobertura(unittest.TestCase):
    def setUp(self):
        fonte = Path(__file__).with_name("populacao.csv")
        self.pop = {r["ano"]: r for r in ler(fonte)}
        self.campos = [
            {"ano": str(ano), "campo": campo, "status": "corresponde"}
            for ano in range(2017, 2025) for campo in PADROES
        ]

    def test_referencias(self):
        self.assertEqual(set(self.pop), set(map(str, range(2017, 2025))))
        validar_populacao(self.pop)
        validar_dicionarios(self.campos)

    def test_lacuna_nao_e_zero(self):
        self.pop["2023"]["populacao_rmc"] = "0"
        with self.assertRaises(ValueError):
            validar_populacao(self.pop)

    def test_idade_fora_do_censo(self):
        self.pop["2024"]["populacao_18_24_rmc"] = "100"
        with self.assertRaises(ValueError):
            validar_populacao(self.pop)

    def test_cobertura_parcial(self):
        self.pop["2022"]["municipios"] = "28"
        with self.assertRaises(ValueError):
            validar_populacao(self.pop)

    def test_definicao_alterada(self):
        self.campos[0]["status"] = "revisar"
        with self.assertRaises(ValueError):
            validar_dicionarios(self.campos)

    def test_campo_duplicado(self):
        self.campos[0] = self.campos[1]
        with self.assertRaises(ValueError):
            validar_dicionarios(self.campos)


class Caminhos(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.raw = Path(temp.name)
        self.legado = self.raw / "historico"
        for ctx in (patch.object(caminhos, "RAW", self.raw),
                    patch.object(caminhos, "LOCAL", self.legado),
                    patch.dict(os.environ, {"RADAR_ZIPS": ""})):
            ctx.start()
            self.addCleanup(ctx.stop)

    def registrar(self, fonte, ano):
        pasta = self.raw / caminhos.FONTES[fonte]["destino"]
        arquivo = pasta / str(ano) / "versao" / "dados.zip"
        arquivo.parent.mkdir(parents=True)
        arquivo.touch()
        item = dict(fonte=fonte, ano=ano, arquivo=arquivo.relative_to(pasta).as_posix())
        (pasta / "_manifest.json").write_text(json.dumps({str(ano): item}), encoding="utf8")
        return arquivo

    def test_fontes_e_anos(self):
        for fonte, ano, nome in (("censo_superior", 2017, "superior_2017.zip"),
                                 ("censo_escolar_escolas", 2024, "escolar.zip"),
                                 ("sinopse_superior", 2024, "sinopse_ok.zip")):
            arquivo = self.registrar(fonte, ano)
            self.assertEqual(caminhos.localizar_zip(nome), arquivo.resolve())

    def test_legado_e_prioridade_explicita(self):
        self.assertEqual(caminhos.localizar_zip("superior.zip"), self.legado / "superior.zip")
        self.registrar("censo_superior", 2024)
        with patch.dict(os.environ, {"RADAR_ZIPS": str(self.legado)}):
            self.assertEqual(caminhos.localizar_zip("superior.zip"), self.legado / "superior.zip")

    def test_manifesto_invalido_nao_recua_para_legado(self):
        arquivo = self.registrar("censo_superior", 2024)
        arquivo.rename(arquivo.with_suffix(".ausente"))
        with self.assertRaises(FileNotFoundError):
            caminhos.localizar_zip("superior.zip")
        manifesto = self.raw / "censo_superior" / "_manifest.json"
        item = dict(fonte="censo_superior", ano=2024, arquivo="../fora.zip")
        manifesto.write_text(json.dumps({"2024": item}), encoding="utf8")
        with self.assertRaises(ValueError):
            caminhos.localizar_zip("superior.zip")


if __name__ == "__main__":
    unittest.main()
