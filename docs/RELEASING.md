# Rilascio

## Pre-release 2.1.0

1. Aggiorna versione in `fragmind/__init__.py`, `main.py` e `pyproject.toml`.
2. Aggiorna `CHANGELOG.md` e `CITATION.cff` con la data.
3. Esegui la suite completa su Windows e Linux.
4. Crea il tag `v2.1.0` e pushalo: il workflow `release.yml` costruisce lo ZIP
   con `package_release.py`, che copia README, LICENSE, CHANGELOG, CITATION e
   `docs/` nella radice del pacchetto, calcola SHA-256 e crea una **pre-release**.
5. Riproduci il pacchetto in locale con
   `python package_release.py --build-dir dist/FRAGMIND \
   --zip release/FRAGMIND_v2.1.0_windows_x64.zip --sha256` e verifica il
   contenuto: documenti nella radice e non solo in `_internal/`, nessun progetto
   `.fragmind`, nessuna immagine di campo, nessun percorso personale, licenze
   incluse.

## Firma

La firma Authenticode gratuita per progetti open source è opzionale. Se non
disponibile, pubblicare lo SHA-256 e documentare il prompt SmartScreen.

## Zenodo

Dopo la release, collega il repository a Zenodo, archivia il tag e aggiungi il
badge DOI al README. Non inventare un DOI prima dell'archiviazione.

## JOSS

JOSS richiede una revisione e una licenza OSI: GPL-3.0-or-later è idonea. Apri
una pre-submission inquiry solo dopo che la validazione dell'arrotondamento è
completa; la 2.1.0 è una pre-release.
