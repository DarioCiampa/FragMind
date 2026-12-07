# SPDX-License-Identifier: GPL-3.0-or-later
"""FRAGMIND – mappatura manuale dei blocchi su immagini UAV.

Avvio:
    python main.py
    python main.py --project percorso/Progetto.fragmind
    python main.py --self-test --self-test-report risultato.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="FRAGMIND", description="Mappatura manuale dei blocchi")
    parser.add_argument("--project", help="Apri un progetto .fragmind all'avvio")
    parser.add_argument("--self-test", action="store_true", help="Esegue un test diagnostico offline e termina")
    parser.add_argument("--self-test-report", help="Percorso del file JSON con l'esito del self-test")
    parser.add_argument("--version", action="version", version="FRAGMIND 2.1.0")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.self_test:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ.setdefault("MPLBACKEND", "Agg")
        from fragmind.selftest import run_self_test

        ok, lines = run_self_test()
        report = "\n".join(lines)
        print(report)
        if args.self_test_report:
            path = Path(args.self_test_report)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"ok": ok, "version": "2.1.0", "platform": sys.platform, "report": lines}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        return 0 if ok else 1
    from fragmind.ui.app import run

    return run(project_path=args.project)


if __name__ == "__main__":
    raise SystemExit(main())
