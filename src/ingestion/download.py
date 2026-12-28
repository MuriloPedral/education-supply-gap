"""Ingestão local dos ZIPs anuais do Inep. Execute com python -m src.ingestion.download."""

import argparse
import hashlib
import json
import re
import shutil
import ssl
import stat
import time
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

import truststore
import yaml
from filelock import FileLock

from src.utils.config import ROOT, data_path, load_settings

BLOCK = 1024 * 1024
MAX_ZIP = 2 * 1024**3
MAX_EXTRACTED = 8 * 1024**3
HASHES = ROOT / "scripts/semana2/hashes.txt"


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def audit_hash(cfg, year):
    name = cfg["zip_2024"] if year == 2024 else f"{cfg['prefixo_auditoria']}_{year}.zip"
    entries = HASHES.read_text(encoding="utf-8-sig").splitlines()
    matches = [digest for digest, key in map(str.split, entries) if key == name]
    if len(matches) != 1 or not re.fullmatch("[0-9a-fA-F]{64}", matches[0]):
        raise ValueError(f"Referência SHA-256 ausente ou ambígua para {name}")
    return matches[0].lower()


def download_file(url, target):
    """Usa os certificados do sistema e reinicia transferências interrompidas."""
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    for attempt in range(3):
        try:
            with urlopen(url, timeout=60, context=context) as response:
                if response.status != 200 or not response.url.startswith("https://"):
                    raise OSError(f"Resposta HTTPS inesperada: {response.status}")
                length = response.headers.get("Content-Length")
                with target.open("wb") as output:
                    while block := response.read(BLOCK):
                        if output.tell() + len(block) > MAX_ZIP:
                            raise ValueError("ZIP excede o limite de download")
                        output.write(block)
                if length and target.stat().st_size != int(length):
                    raise OSError("Transferência incompleta")
            return
        except (OSError, HTTPException):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def extract_files(archive, cfg, year, staging, cached_files=None):
    """Valida os membros e só grava arquivos regulares selecionados, sem subpastas."""
    if cfg.get("formato") == "ods":
        patterns = {"anexos": cfg["anexos_regex"]}
    elif "ies_regex" in cfg:
        patterns = {"cursos": cfg["arquivo_regex"], "ies": cfg["ies_regex"]}
    else:
        patterns = {"escolas": cfg["arquivo_regex"]}

    selected = {}
    total_size = 0
    with ZipFile(archive) as z:
        for member in z.infolist():
            path = PureWindowsPath(member.filename)
            kind = stat.S_IFMT(member.external_attr >> 16)
            if path.anchor or ".." in path.parts or ":" in member.filename or kind == stat.S_IFLNK:
                raise ValueError(f"Caminho inseguro no ZIP: {member.filename}")
            if member.is_dir():
                continue
            for role, pattern in patterns.items():
                match = re.fullmatch(pattern, path.name)
                if not match:
                    continue
                if Path(path.name).stem.split("_")[-1] != str(year):
                    raise ValueError(f"Ano divergente: {member.filename}")
                key = role
                if role == "anexos":
                    key = "8." + match["anexo"]
                if key in selected or kind not in (0, stat.S_IFREG) or member.file_size == 0:
                    raise ValueError(f"Membro duplicado, especial ou vazio: {member.filename}")
                selected[key] = member
                total_size += member.file_size
        expected = {"8.2", "8.3"} if "anexos" in patterns else set(patterns)
        if set(selected) != expected or total_size > MAX_EXTRACTED:
            raise ValueError(f"Conteúdo ou tamanho inesperado no ZIP de {year}")

        files = {}
        for key, member in selected.items():
            name = PureWindowsPath(member.filename).name
            old = (cached_files or {}).get(key, {})
            local = archive.parent / name
            if (old.get("membro") == member.filename and old.get("arquivo") == name
                    and local.is_file() and not local.is_symlink()
                    and local.stat().st_size == old.get("bytes") == member.file_size
                    and sha256(local) == old.get("sha256")):
                files[key] = old
                continue
            target = staging / name
            with z.open(member) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, BLOCK)
            files[key] = {"membro": member.filename, "arquivo": name,
                          "bytes": target.stat().st_size, "sha256": sha256(target)}
        return files


def save_json(path, value):
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def fetch(source, cfg, year, root, batch, force=False):
    """Publica somente edições validadas. O manifesto aponta para a última cópia válida."""
    url = cfg["url_template"].format(ano=year)
    folder = root / str(year)
    folder.mkdir(parents=True, exist_ok=True)
    manifest_path = root / "_manifest.json"
    event = dict(fonte=source, ano=year, lote=batch, url=url, inicio=now())
    with FileLock(root / ".download.lock", timeout=600):
        try:
            manifest = {}
            if manifest_path.exists():
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            expected = audit_hash(cfg, year)
            # O hash separa revisões da mesma edição sem invalidar o lote anterior.
            version = folder / expected
            archive = version / f"{cfg['destino']}_{year}.zip"
            previous = manifest.get(str(year), {})
            if previous.get("sha256") != expected:
                previous = {}
            cached = (not force and archive.is_file() and not archive.is_symlink()
                      and sha256(archive) == expected)
            with TemporaryDirectory(dir=folder) as temp:
                staging = Path(temp)
                if cached:
                    path = archive
                    downloaded = previous.get("baixado_em") or datetime.fromtimestamp(
                        path.stat().st_mtime, timezone.utc
                    ).isoformat()
                else:
                    path = staging / archive.name
                    download_file(url, path)
                    downloaded = now()
                    if sha256(path) != expected:
                        raise ValueError(f"SHA-256 divergente em {year}. Conferir edição do Inep.")
                cached_files = previous.get("arquivos") if cached else None
                files = extract_files(path, cfg, year, staging, cached_files)
                version.mkdir(exist_ok=True)
                for item in staging.iterdir():
                    item.replace(version / item.name)
            event.update(status="reutilizado" if cached else "baixado",
                         arquivo=archive.relative_to(root).as_posix(), bytes=archive.stat().st_size,
                         sha256=expected, baixado_em=downloaded, arquivos=files, fim=now())
            manifest[str(year)] = event
            save_json(manifest_path, manifest)
            return event
        except Exception as exc:
            event.update(status="falha", erro=str(exc), fim=now())
            raise
        finally:
            logs = root / "_execucoes"
            logs.mkdir(exist_ok=True)
            save_json(logs / f"{batch}_{year}.json", event)


def main():
    sources = yaml.safe_load((ROOT / "config/sources.yml").read_text(encoding="utf-8"))["sources"]
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fonte", choices=sources)
    group.add_argument("--todas", action="store_true", help="Todas as fontes ZIP de sources.yml")
    parser.add_argument("--anos", type=int, nargs="+")
    parser.add_argument("--force", action="store_true", help="Baixar de novo mesmo com ZIP válido")
    args = parser.parse_args()
    scope = load_settings()["scope"]
    plan = []
    for source in (sources if args.todas else [args.fonte]):
        cfg = sources[source]
        for year in dict.fromkeys(args.anos or cfg["anos"]):
            if year not in cfg["anos"] or not scope["ano_inicio"] <= year <= scope["ano_fim"]:
                parser.error(f"Edição fora do recorte: {source} {year}")
            plan.append((source, cfg, year))

    batch = uuid4().hex
    for source, cfg, year in plan:
        root = data_path("raw", cfg["destino"])
        print(f"{source} {year} | lote {batch}", flush=True)
        try:
            result = fetch(source, cfg, year, root, batch, args.force)
        except (ValueError, OSError, BadZipFile, HTTPException) as exc:
            parser.exit(1, f"Falha em {source} {year}: {exc}\n")
        print(f"{result['status']} | {result['bytes']} bytes | {result['sha256']}", flush=True)


if __name__ == "__main__":
    main()
