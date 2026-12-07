# FRAGMIND 2.1 — mappatura manuale dei blocchi

FRAGMIND è un'applicazione desktop per **tracciare manualmente** i blocchi su
immagini UAV o fotografie di detrito e misurarne la geometria proiettata 2D.
Funziona interamente **offline, su CPU**, senza GPU, cloud, account o API a
pagamento.

> **Ambito.** FRAGMIND 2.x **non** fa segmentazione automatica, **non** stima
> volumi, granulometria completa, analisi spaziale o indici di frammentazione.
> Il dato primo è il poligono tracciato dall'operatore. Area, L, W, D_eq e
> perimetro sono misure 2D apparenti. Il terzo asse non è osservabile in una
> singola proiezione: senza un `c_esterno` documentato non si calcolano
> Krumbein, Zingg o il triangolo di Sneed & Folk. La matrice è una frazione
> areale, non una composizione mineralogica.

## Cosa è cambiato nella 2.1

- Copertura e matrice con **geometria esatta (Shapely)**: `1 − area(unione
  visibile ∩ ROI) / area(ROI)`, ROI dal poligono.
- Sovrapposizioni classificate come **Sopra / Sotto / Errore (ritaglia)**; le
  statistiche usano solo la parte visibile.
- Rimossi `c` e Krumbein da report, tabelle, CSV ed Excel salvo `c_esterno`.
- Aggiunti **L** e **W** di Feret, **Riley √(Di/Dc)**, circolarità, solidità,
  convessità e allungamento W/L.
- Arrotondamento con apertura morfologica e ricampionamento Chaikin
  corner-preserving; soglia di classificabilità dichiarata.
- Calibrazione con **due segmenti ortogonali**, GSD in cm/px, anisotropia e
  incertezza propagata a lunghezze (1×) e aree (2×).
- Statistiche complete: N, mediana e IC bootstrap, IQR, media aritmetica e
  geometrica, DS, min/max, D16/D50/D84, moda KDE con banda; per numero e per
  area proiettata; soglia D_eq configurabile.
- Report con ritaglio della ROI, istogrammi log, classificazione
  Udden–Wentworth/Blair & McPherson e Folk (1980) con grafico della
  distribuzione, ID/gap dichiarati, orientazione 0–180°, bibliografia unica in
  `references.bib`.

## Validazione

Le tre fixture reali (Meneuve, Tartaruga, PlanaVal) danno una matrice esatta di
**10,50 / 22,04 / 16,78%** e rispettano l'invariante copertura ≤ somma delle
aree. La suite `tests/test_p0_geometry.py` verifica questi valori. Il 16,78% di
PlanaVal è calcolato sui **139 poligoni della fixture**, non su un report della
foto DJI_0610: un report con 95 blocchi e una ROI diversa produce un valore
diverso (11,4%) per differenza di tracciamento e popolazione, non per una
regressione dello stesso dato.

La suite sintetica `tests/test_p0_roundness_validation.py` verifica
l'indipendenza dalla scala e dalla densità dei vertici su poligoni con raggio di
spigolo noto, senza rumore. **Con rumore di clic ±1,5 px lo stimatore di
arrotondamento è ancora distorto verso il basso**: i valori restano
**provvisori** e la release 2.1.0 va considerata una **pre-release** finché
questa validazione non è completata. I valori inferiori a 0,12 sono riportati
come «fuori scala», non come «molto angolosi».

## Installazione

Requisiti: Python 3.12–3.14, circa 500 MB liberi. Windows, Linux e macOS.

```bash
python -m venv .venv
# Windows
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
# Linux/macOS
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

Build onedir:

```bash
.venv/Scripts/python -m PyInstaller --clean --noconfirm fragmind.spec
.venv/Scripts/python package_release.py --build-dir dist/FRAGMIND
```

`package_release.py` copia README, LICENSE, CHANGELOG, CITATION e `docs/`
accanto a `FRAGMIND.exe` (PyInstaller li mette solo in `_internal/`) e con
`--zip ... --sha256` crea l'archivio di release. L'eseguibile non firmato può
attivare SmartScreen: pubblicare il file e il suo SHA-256 nella Release. La firma gratuita per progetti open source è opzionale.

## Flusso di lavoro

1. Crea un progetto `*.fragmind`; l'immagine originale viene copiata e non
   modificata.
2. Calibra con due segmenti ortogonali e le distanze reali note. Senza
   calibrazione le misure restano in pixel.
3. Disegna la ROI.
4. Traccia i blocchi con Vertici o Pennello. Se un nuovo poligono interseca uno
   esistente, scegli «Sopra», «Sotto» o «Errore (ritaglia)».
5. Controlla il riepilogo (soglia D_eq configurabile) e genera report/CSV/Excel.

## Test

```bash
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg .venv/bin/python -m pytest -q
```

La CI esegue Windows e Ubuntu con Python 3.12–3.14, `ruff`, `pytest` con
copertura e controlla che non restino segnaposto non verificati, chiavi
bibliografiche mancanti o sovrapposizioni non risolte nelle fixture.

## Struttura del repository

```text
fragmind/            codice applicativo
tests/               test automatici e fixture sintetiche/anonimizzate
docs/                metodo e validazione
examples/            dati sintetici, nessuna immagine personale
fragmind.spec        specifica PyInstaller
.github/workflows/   CI e release
references.bib       unica fonte bibliografica
```

## Privacy

Nessun dato viene inviato all'esterno. Immagini, progetti `.fragmind`, percorsi
personali e dati di campo non appartengono al repository. Il report usa solo il
nome del file, mai percorsi assoluti.

## Licenza

Codice: **GPL-3.0-or-later** (vedi `LICENSE`). Documentazione: CC BY 4.0.
Dipendenze di terze parti: vedi `THIRD_PARTY_LICENSES.md`. Il software è fornito
«così com'è», senza garanzia di idoneità a decisioni geotecniche o professionali
senza validazione indipendente.

## Citazione

Vedi `CITATION.cff`. Ogni release può ottenere un DOI Zenodo gratuito; il badge
va aggiunto al README dopo la prima archiviazione.
