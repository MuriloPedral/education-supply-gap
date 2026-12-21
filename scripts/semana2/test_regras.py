"""Testes rápidos, sem ZIPs ou acesso à internet."""
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
