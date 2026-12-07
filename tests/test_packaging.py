# SPDX-License-Identifier: GPL-3.0-or-later
"""Il pacchetto di release espone i documenti nella radice, non solo in _internal."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_DIR / "package_release.py"

ROOT_DOCUMENTS = (
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CITATION.cff",
    "docs/DESCRIZIONE_COMPLETA.md",
)


def test_release_zip_keeps_documents_at_root(tmp_path):
    build_dir = tmp_path / "FRAGMIND"
    (build_dir / "_internal").mkdir(parents=True)
    (build_dir / "FRAGMIND.exe").write_bytes(b"stub")
    (build_dir / "_internal" / "README.md").write_text("interna", encoding="utf-8")
    zip_path = tmp_path / "FRAGMIND_vtest_windows_x64.zip"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--build-dir",
            str(build_dir),
            "--zip",
            str(zip_path),
            "--sha256",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    for relative in ROOT_DOCUMENTS:
        assert (build_dir / relative).is_file(), relative

    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
    assert set(ROOT_DOCUMENTS) <= names
    assert "FRAGMIND.exe" in names
    assert "_internal/README.md" in names

    checksum = zip_path.with_name(zip_path.name + ".sha256")
    content = checksum.read_bytes()
    assert content.endswith(b"\n")
    assert b"\r" not in content


def test_release_check_rejects_incomplete_package(tmp_path):
    build_dir = tmp_path / "FRAGMIND"
    build_dir.mkdir()

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--check", "--build-dir", str(build_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "FRAGMIND.exe" in result.stderr
