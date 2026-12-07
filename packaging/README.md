# Packaging

La specifica PyInstaller è mantenuta in `../fragmind.spec` per compatibilità con
`build_eseguibile.bat`. La build di release usa:

```bash
python -m PyInstaller --clean --noconfirm fragmind.spec
```

Produce una cartella onedir `dist/FRAGMIND/`: distribuire l'intera cartella, non
il solo eseguibile.

PyInstaller colloca i `datas` in `_internal/`. `../package_release.py` copia i
documenti anche nella **radice** del pacchetto — `README.md`, `LICENSE`,
`CHANGELOG.md`, `CITATION.cff`, `LEGGIMI_RAPIDO.txt`, `DATASET.md`,
`THIRD_PARTY_LICENSES.md`, `references.bib`, le note di rilascio della versione
corrente e tutti i file di `docs/` — e crea lo ZIP con il checksum:

```bash
python package_release.py --build-dir dist/FRAGMIND
python package_release.py --build-dir dist/FRAGMIND \
    --zip release/FRAGMIND_v2.1.0_windows_x64.zip --sha256
python package_release.py --check --build-dir dist/FRAGMIND
```

Lo script legge la versione da `fragmind/__init__.py` e fallisce se un documento
manca, è vuoto o se il pacchetto contiene `VERIFICA_TECNICA.txt`.

Prima della release verificare che l'eseguibile non contenga percorsi personali,
progetti `.fragmind`, immagini di campo o file `VERIFICA_TECNICA.txt`.
