"""Revisão independente das definições B, C e D no primeiro anexo do Superior."""
import csv
import io
import re
import unicodedata
from zipfile import ZipFile
from openpyxl import load_workbook

from caminhos import BASE, localizar_zip
PADROES = {
    "QT_ING": ["ingressantes"],
    "QT_ING_18_24": ["ingressantes", "18 a 24"],
    "QT_ING_PROCESCPUBLICA": ["ingressantes", "ensino medio", "publica"],
    "QT_ING_PROCESCPRIVADA": ["ingressantes", "ensino medio", "privada"],
    "QT_ING_PROCNAOINFORMADA": ["ingressantes", "nao informaram", "ensino medio"],
    "QT_MAT": ["matriculas"],
    "QT_MAT_FEM": ["matriculas", "feminino"],
    "QT_MAT_MASC": ["matriculas", "masculino"],
    "TP_REDE": ["1 publica", "2 privada"],
    "TP_GRAU_ACADEMICO": ["1 bacharelado", "2 licenciatura", "3 tecnologico", "4 bacharelado e licenciatura"],
    "QT_ING_OUTRA_FORMA": ["ingressantes", "outras formas"],
    "QT_INSC_VG_NOVA": ["inscritos", "vagas novas"],
}
for prefixo, palavra in [("QT_INSCRITO_TOTAL", "inscritos"), ("QT_VG_TOTAL", "vagas"), ("QT_MAT", "matriculas")]:
    for turno in ("", "DIURNO", "NOTURNO"):
        PADROES[prefixo + ("_" + turno if turno else "")] = [palavra, turno.lower()]
for tipo, termo in [("NOVA", "novas"), ("REMANESC", "remanescentes")]:
    PADROES["QT_VG_" + tipo] = ["vagas", termo]
    PADROES["QT_ING_VG_" + tipo] = ["ingressantes", termo]


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def conferir(ano, path):
    campos = {}
    with ZipFile(path) as z:
        for n in z.namelist():
            if n.lower().endswith(".xlsx") and "~$" not in n:
                wb = load_workbook(io.BytesIO(z.read(n)), read_only=True, data_only=True)
                for aba in wb:
                    if "curso" not in aba.title.lower():
                        continue
                    for linha in aba.values:
                        for i, celula in enumerate(linha[:4]):
                            var = str(celula).strip()
                            if var in PADROES:
                                campos[var] = " ".join(" ".join(str(c).split()) for c in linha[i+1:] if c and c not in ["s", "n"])
                wb.close()
    for var, padroes in PADROES.items():
        desc = campos.get(var, "")
        falhas = [p for p in padroes if p not in normalizar(desc)]
        yield [ano, var, "revisar" if falhas else "corresponde", " | ".join(falhas), desc]


def validar_dicionarios(linhas):
    esperados = {(str(ano), campo) for ano in range(2017, 2025) for campo in PADROES}
    conferidos = {(r["ano"], r["campo"]) for r in linhas if r["status"] == "corresponde"}
    if len(linhas) != 192 or conferidos != esperados:
        raise ValueError("Revisar as 192 definições anuais de B, C e D")


if __name__ == "__main__":
    with (BASE / "escolar_revisao_bcd.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["ano", "campo", "status", "termo_ausente", "definicao"])
        for ano in range(2017, 2025):
            arquivo = localizar_zip("superior.zip" if ano == 2024 else f"superior_{ano}.zip")
            if not arquivo.exists():
                print(ano, "pendente")
                continue
            for item in conferir(ano, arquivo):
                out.writerow(item)
                if item[2] == "revisar":
                    print(*item[:4])
    with (BASE / "escolar_revisao_bcd.csv").open(encoding="utf-8", newline="") as f:
        validar_dicionarios(list(csv.DictReader(f)))
