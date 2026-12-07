# Licenze di terze parti

FRAGMIND 2.1 è distribuito con GPL-3.0-or-later. Le dipendenze mantengono le
proprie licenze; questo file va incluso nella cartella onedir e aggiornato con
`python -m piplicenses --format=markdown` prima di una release.

| Componente | Licenza | Note |
|---|---|---|
| PySide6 / Qt 6 | LGPL-3.0 / GPL-3.0 / commerciale | In distribuzione dinamica LGPL: includere il testo LGPL, i file di licenza Qt e consentire la sostituzione delle librerie Qt. Non usare il build statico. |
| OpenCV (opencv-python-headless) | Apache-2.0 | Include componenti di terze parti; vedere `cv2/LICENSE-3RD-PARTY.txt`. |
| NumPy | BSD-3-Clause | — |
| SciPy | BSD-3-Clause | — |
| pandas | BSD-3-Clause | — |
| Matplotlib | PSF-based (Matplotlib License) | — |
| ReportLab | BSD-3-Clause | — |
| openpyxl | MIT | — |
| Shapely | BSD-3-Clause | Include GEOS (LGPL-2.1) come libreria dinamica. |
| tifffile | BSD-3-Clause | — |
| Pillow | MIT-CMU | — |
| PyInstaller (solo build) | GPL-2.0 con eccezione per l'eseguibile | L'eccezione permette di distribuire l'eseguibile con licenza diversa. |

## Qt / LGPL

La build onedir usa Qt come libreria condivisa. Chi ridistribuisce la cartella
deve:

1. includere questo file e i testi di licenza delle librerie Qt;
2. non impedire la sostituzione dei file Qt con versioni compatibili;
3. rendere disponibile il codice sorgente di FRAGMIND secondo la GPL-3.0-or-later.

Verificare le condizioni correnti sul sito ufficiale Qt prima di ogni release.
