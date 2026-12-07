#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemblaggio del pacchetto di release FRAGMIND.

PyInstaller in modalita onedir colloca i ``datas`` in ``_internal/``. Questo
script copia i documenti di progetto anche nella radice della build, crea lo ZIP
con percorsi POSIX e scrive il checksum SHA-256 con newline LF.

Uso:
    python package_release.py --build-dir dist/FRAGMIND
    python package_release.py --build-dir dist/FRAGMIND \
        --zip release/FRAGMIND_v2.1.0_windows_x64.zip --sha256
    python package_release.py --check --build-dir dist/FRAGMIND
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
BUILD_DIR_DEFAULT = PROJECT_DIR / "dist" / "FRAGMIND"

# Documenti che devono stare nella radice del pacchetto, non solo in _internal/.
ROOT_DOCUMENTS = (
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CITATION.cff",
    "LEGGIMI_RAPIDO.txt",
    "DATASET.md",
    "THIRD_PARTY_LICENSES.md",
    "references.bib",
)
DOCS_DIRECTORY = "docs"
EXECUTABLE = "FRAGMIND.exe"
VERSION_PATTERN = re.compile(r'^__version__ = "([^"]+)"', re.MULTILINE)


class PackagingError(RuntimeError):
    """Documento mancante o build non valida."""


def read_version(project_dir: Path = PROJECT_DIR) -> str:
    """Legge la versione da ``fragmind/__init__.py``."""
    version_file = project_dir / "fragmind" / "__init__.py"
    match = VERSION_PATTERN.search(version_file.read_text(encoding="utf-8"))
    if match is None:
        raise PackagingError(f"versione non trovata in {version_file}")
    return match.group(1)


def release_documents(project_dir: Path = PROJECT_DIR) -> tuple[str, ...]:
    """Documenti da copiare nella radice, note di rilascio della versione corrente incluse."""
    return ROOT_DOCUMENTS + (f"RELEASE_NOTES_v{read_version(project_dir)}.md",)


def documentation_files(project_dir: Path = PROJECT_DIR) -> list[Path]:
    """Tutti i documenti Markdown della cartella ``docs/``."""
    files = sorted(path for path in (project_dir / DOCS_DIRECTORY).glob("*.md") if path.is_file())
    if not files:
        raise PackagingError(f"nessun documento in {project_dir / DOCS_DIRECTORY}")
    return files


def stage(build_dir: Path, project_dir: Path = PROJECT_DIR) -> list[Path]:
    """Copia i documenti nella radice della build, accanto a ``FRAGMIND.exe``."""
    executable = build_dir / EXECUTABLE
    if not executable.is_file():
        raise PackagingError(f"eseguibile assente: {executable}; esegui prima PyInstaller")

    copied: list[Path] = []
    for name in release_documents(project_dir):
        source = project_dir / name
        if not source.is_file() or source.stat().st_size == 0:
            raise PackagingError(f"documento di release assente o vuoto: {source}")
        target = build_dir / name
        shutil.copy2(source, target)
        copied.append(target)

    docs_target = build_dir / DOCS_DIRECTORY
    docs_target.mkdir(parents=True, exist_ok=True)
    for source in documentation_files(project_dir):
        target = docs_target / source.name
        shutil.copy2(source, target)
        copied.append(target)
    return copied


def verify(build_dir: Path, project_dir: Path = PROJECT_DIR) -> list[str]:
    """Elenca i problemi del pacchetto; lista vuota se i documenti sono al loro posto."""
    problems: list[str] = []
    if not (build_dir / EXECUTABLE).is_file():
        problems.append(f"manca l'eseguibile {EXECUTABLE}")
    for name in release_documents(project_dir):
        target = build_dir / name
        if not target.is_file():
            problems.append(f"manca nella radice: {name}")
        elif target.stat().st_size == 0:
            problems.append(f"vuoto nella radice: {name}")
    for source in documentation_files(project_dir):
        target = build_dir / DOCS_DIRECTORY / source.name
        if not target.is_file():
            problems.append(f"manca nella radice: {DOCS_DIRECTORY}/{source.name}")
    if (build_dir / "VERIFICA_TECNICA.txt").exists():
        problems.append("VERIFICA_TECNICA.txt personale presente nel pacchetto")
    return problems


def create_zip(build_dir: Path, zip_path: Path) -> Path:
    """Crea lo ZIP con percorsi POSIX ordinati, senza cartella contenitore."""
    files = sorted(
        (path for path in build_dir.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(build_dir).as_posix(),
    )
    if not files:
        raise PackagingError(f"build vuota: {build_dir}")
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, arcname=path.relative_to(build_dir).as_posix())
    return zip_path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_checksum(zip_path: Path) -> Path:
    """Scrive ``<zip>.sha256`` in formato ``sha256sum`` con newline LF."""
    checksum_path = zip_path.with_name(zip_path.name + ".sha256")
    checksum_path.write_text(
        f"{sha256_file(zip_path)}  {zip_path.name}\n",
        encoding="ascii",
        newline="\n",
    )
    return checksum_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepara il pacchetto di release FRAGMIND.")
    parser.add_argument("--build-dir", type=Path, default=BUILD_DIR_DEFAULT)
    parser.add_argument("--project-dir", type=Path, default=PROJECT_DIR, help=argparse.SUPPRESS)
    parser.add_argument("--zip", dest="zip_path", type=Path, help="crea lo ZIP nel percorso indicato")
    parser.add_argument("--sha256", action="store_true", help="scrive <zip>.sha256")
    parser.add_argument("--check", action="store_true", help="verifica soltanto, senza copiare")
    args = parser.parse_args(argv)

    build_dir = args.build_dir.resolve()
    try:
        if not args.check:
            copied = stage(build_dir, args.project_dir)
            print(f"Documenti nella radice: {len(copied)}")
            for path in copied:
                print(f"  {path.relative_to(build_dir).as_posix()}")

        problems = verify(build_dir, args.project_dir)
        if problems:
            for problem in problems:
                print(f"errore: {problem}", file=sys.stderr)
            return 1

        files = [path for path in build_dir.rglob("*") if path.is_file()]
        total_mb = sum(path.stat().st_size for path in files) / (1024 * 1024)
        print(f"Pacchetto: {len(files)} file, {total_mb:.1f} MB")

        if args.zip_path is not None:
            archive = create_zip(build_dir, args.zip_path.resolve())
            print(f"ZIP: {archive} ({archive.stat().st_size / (1024 * 1024):.1f} MB)")
            if args.sha256:
                checksum = write_checksum(archive)
                print(f"SHA-256: {checksum.read_text(encoding='ascii').split()[0]}")
        elif args.sha256:
            raise PackagingError("--sha256 richiede --zip")
    except PackagingError as exc:
        print(f"errore: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
