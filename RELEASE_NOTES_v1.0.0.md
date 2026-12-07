# FRAGMIND 1.0.0 — Windows x64

Prima release pubblica di **FRAGMIND — Rock Fragmentation Analyzer**: analisi offline di detrito roccioso da fotografie digitali e immagini UAV, solo CPU.

## Asset

| File | Dimensione | SHA-256 |
|---|---|---|
| `FRAGMIND_1.0.0_windows_x64.zip` | 178.496.470 byte (170 MiB) | `54e968f179c5f9150d29741a73fbbaa003dcc531d009d855227283d84bfe0bb7` |

Lo ZIP contiene la build **onedir** completa: `FRAGMIND.exe`, `_internal/`, README, guida rapida, verifica tecnica, dataset, changelog, licenza e descrizione completa. 1.486 file.

> Non è il solo eseguibile: estrai **tutta** la cartella `FRAGMIND` e avvia `FRAGMIND.exe` da lì. Spostare solo il `.exe` non funziona.

## Requisiti

- Windows 10/11 a 64 bit.
- CPU (nessuna GPU, nessun CUDA).
- Circa 500 MB di spazio dopo l'estrazione.
- Nessun bisogno di Python, internet o account.

L'eseguibile non è firmato: al primo avvio Windows SmartScreen può chiedere una conferma (*Ulteriori informazioni → Esegui comunque*).

## Novità

- Modalità **Detrito UAV** con maschere di esclusione per vegetazione, neve e cielo, blob multi-scala e watershed sul gradiente.
- **Filtro di confidenza sul bordo** (default 0,33), tarato sui 308 clasti SAM di DJI_0298: rimuove il 5,6 % delle etichette senza perdere nessuno dei 177 clasti verificati abbinati.
- **ROI disegnata dall'utente**, salvata nel progetto; statistiche, export e report calcolati solo nell'area scelta.
- Progetti `*.fragmind` con SQLite, originali immutabili, maschere, cronologia e report PDF.
- Morfometria 2D, granulometria per numero e per area, fit, analisi spaziale con Moran's I, nove indici di frammentazione, correlazioni, confronto tra depositi.
- Export CSV, Excel multi-foglio, GeoJSON e CSV georeferenziato; report PDF con metodologia e limitazioni.

## Verifica dell'installazione

Da terminale, nella cartella estratta:

```powershell
.\FRAGMIND.exe --self-test --self-test-report exe_selftest.json
Get-Content exe_selftest.json
```

Esito atteso: `rc=0`, `SELF-TEST OK`, 21 blocchi, D50 = 7,626 cm, 3/3 fit, maschera riaperta identica, Excel e PDF validi, finestra Qt costruita e chiusa.

## Limiti da leggere prima dell'uso

FRAGMIND misura **proiezioni 2D**: non stima volumi né masse. Senza calibrazione a due punti le misure restano in pixel. Blocchi occlusi o fusi possono richiedere correzione manuale. Il filtro di confidenza è tarato su una sola scena annotata e va verificato sull'overlay in scene molto innevate, boscose o con pietre appiattite. Dettagli in `docs/DESCRIZIONE_COMPLETA.md` e `VERIFICA_TECNICA.txt`.

## Privacy

Nessuna connessione di rete, nessuna telemetria: immagini, progetti e report restano sul computer.
