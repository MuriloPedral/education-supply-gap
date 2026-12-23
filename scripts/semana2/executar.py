"""Reproduz a auditoria offline com as edições conferidas."""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from caminhos import BASE, localizar_zip

PASTA = Path(__file__).resolve().parent


def verificar():
    arquivos = (PASTA / "hashes.txt").read_text(encoding="utf-8-sig").splitlines()
    nomes = set()
    for linha in arquivos:
        esperado, nome = linha.split()
        with localizar_zip(nome).open("rb") as entrada:
            obtido = hashlib.file_digest(entrada, "sha256").hexdigest()
        if obtido != esperado.lower():
            raise ValueError(f"Edição divergente: {nome}")
        nomes.add(nome)
    if len(nomes) != 24 or len(arquivos) != 24:
        raise ValueError("Esperados 24 ZIPs distintos")


def rodar(script, **opcoes):
    return subprocess.run([sys.executable, "-B", str(PASTA / script)], check=True, **opcoes)


if __name__ == "__main__":
    verificar()
    shutil.copyfile(PASTA / "populacao.csv", BASE / "populacao.csv")
    for etapa in ("escolar.py", "superior.py", "escolar_revisao_bcd.py", "sinopse.py"):
        rodar(etapa)
    resultado = rodar("revisar.py", stdout=subprocess.PIPE)
    (BASE / "recontagem.txt").write_bytes(resultado.stdout)
    rodar("consolidar.py")
    print("Resultados internos em", BASE)
