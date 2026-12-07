# Changelog

Tutte le modifiche rilevanti di FRAGMIND. Formato ispirato a [Keep a Changelog](https://keepachangelog.com/it/1.1.0/); versioni secondo [SemVer](https://semver.org/lang/it/).

## [2.1.0] — 2026-12-07 — pre-release

Correzioni scientifiche P0 e report P1. La release è una **pre-release** finché
la validazione dell'arrotondamento sotto rumore di clic non è completata.

### Corretto

- Matrice e copertura con geometria esatta Shapely: `1 − area(unione visibile ∩ ROI) / area(ROI)`; eliminato il metodo raster dal report.
- Sovrapposizioni tra blocchi classificate come Sopra / Sotto / Errore; le statistiche usano solo `visible` e la copertura non supera la somma delle aree.
- Rimossi `c` e sfericità di Krumbein da report, tabelle, CSV ed Excel senza `c_esterno`; aggiunti L/W di Feret, Riley √(Di/Dc), circolarità, solidità, convessità e allungamento W/L.
- Arrotondamento con apertura morfologica e ricampionamento Chaikin corner-preserving; soglia di classificabilità esplicita e valori <0,12 «fuori scala».
- Calibrazione con due segmenti ortogonali, GSD in cm/px, anisotropia e incertezza propagata; gap sotto un pixel riportati come «< risoluzione».
- Percorsi personali rimossi da progetto, cronologia, Excel e PDF: import e migrazione salvano solo il nome del file.
- Figura della ROI riscritta: numeri scalati sulla larghezza del ritaglio, disegno 1:1 senza interpolazione, etichette non sovrapposte.
- Bibliografia corretta: parser delle graffe annidate (`Piégay` non è più troncato), accenti LaTeX convertiti in Unicode, Riley 1941 94–97, aggiunto Toussaint 1983; Barrett 1980 non è più citato per la calibrazione.
- Classi granulometriche allineate al prospetto USGS SIR 2019-5073: serie unica «molto fine / fine / media / grossa / molto grossa» e «fini / medi / grossi / molto grossi».
- Popolazioni dichiarate: Figure 3–5 usano la stessa soglia D_eq del riepilogo, Figura 2 e tabella 6 mostrano tutti i blocchi tracciati.
- Spazio interblocco sotto la risoluzione riportato come «< risoluzione», con numero di contatti su blocchi; il report dichiara che misura il tracciamento, non uno spazio fisico.
- Intestazioni tenute insieme al primo paragrafo (`keepWithNext`) e pagina delle limitazioni senza salto forzato.
- Schema di progetto 4 documentato anche nel CHANGELOG; le colonne legacy di sfericità restano vuote senza `c_esterno` e non compaiono nei report.

### Aggiunto

- Statistiche N, mediana con IC bootstrap 2000, IQR, media aritmetica/geometrica, DS n−1, min/max, D16/D50/D84, moda KDE log con banda; per numero e per area proiettata.
- Soglia D_eq configurabile (default 20 px), tabella degli esclusi, statistiche con e senza soglia.
- Report con Figura 1 ritagliata sulla ROI, istogrammi log, ID/gap dichiarati, orientazione 0–180°, citazioni da `references.bib`.
- Classificazione granulometrica Udden–Wentworth/Blair & McPherson e Folk (1980) con grafico della distribuzione per numero e per area proiettata.
- Schema di progetto 4: ROI, impostazioni di vista, colonne morfometriche 2.1 e migrazione automatica dallo schema 3.
- Licenza GPL-3.0-or-later, intestazioni SPDX, CI Windows/Ubuntu Python 3.12–3.14.

### Limiti noti

- L'arrotondamento resta sensibile al rumore di clic ±1,5 px; la suite sintetica noiseless passa, quella rumorosa documenta la distorsione. Non usare le classi per interpretazioni geologiche finché la validazione non è completata.

## [2.0.0] — 2026-12-04

Riscrittura completa: **mappatura manuale dei singoli blocchi**. La segmentazione automatica e le analisi della pipeline 1.x non fanno più parte dell'applicazione.

### Cambiato

- Il dato primo è il **poligono tracciato dall'operatore**, non una maschera automatica. Le misure sono derivate e ricalcolabili; il progetto salva i vertici in `polygon_json` (schema 3).
- Nuovo flusso: calibrazione GSD a due punti, ROI, tracciamento manuale, tabella dei blocchi, riepilogo medio/modale della ROI, report PDF.
- **Terna assi apparente 2D**: a = lato maggiore del rettangolo minimo orientato, b = lato minore, c = Feret minimo. Il vero spessore 3D non viene inventato.
- **Arrotondamento Wadell** con fit geometrico adattivo dei raggi di curvatura e classi Powers/Folk; blocchi sotto 8 px di raggio inscritto dichiarati `n/d`.
- **Sfericità Krumbein** `(b·c/a²)^(1/3)` con classi Folk.
- **Matrice areale** e spazio interblocco dalla distanza minima bordo-bordo; nessuna stima volumetrica o composizionale.
- Statistiche ROI con media, mediana, moda, DS, minimo, massimo e classi modali; media non pesata (ogni blocco conta 1).

### Aggiunto

- Strumenti **Vertici** (chiusura magnetica sul primo), **Pennello** (tratto semplificato e chiuso), **Seleziona**, **Cancella**.
- **Undo/redo** per singolo vertice, striscia di pennello, chiusura e cancellazione (`Ctrl+Z` / `Ctrl+Y`).
- **Regolazioni di visualizzazione** di esposizione, contrasto e nitidezza in qualsiasi momento; non modificano i pixel né le misure.
- Pannello **Blocchi misurati** con area, D_eq, a, b, c, arrotondamento, classe, sfericità e classe.
- Riepilogo ROI con valori medi e modali, classi Powers/Folk, frazione di matrice e spazio interblocco.
- Report PDF con immagine e poligoni numerati, grafici delle distribuzioni, scatter forma, assi apparenti, matrice, tabelle e allegati.
- Export CSV/Excel con misure metriche e in pixel, classi, matrice e poligoni.
- Migrazione automatica dei progetti 1.x allo schema 3; i vecchi blocchi senza poligono vanno ritracciati.

### Rimosso

- Segmentazione automatica, modalità `auto`/`edges`/`threshold`/`contours`/`debris`, maschere di scena, granulometria, analisi spaziale, indicatori di frammentazione e correlazioni della pipeline 1.x.
- Dipendenza runtime da `scikit-image`.

### Verifiche

- `pytest`: 31 test superati.
- Self-test: progetto SQLite, poligoni, statistiche, CSV, Excel, PDF e finestra Qt offscreen.

## [1.1.1] — 2026-12-04

Correzione del crash `QGraphicsPathItem already deleted` nella vista immagine.

### Corretto
- Dopo aver disegnato una ROI, la prima segmentazione (o il passaggio al confronto affiancato) sollevava `RuntimeError: libshiboken: Internal C++ object (PySide6.QtWidgets.QGraphicsPathItem) already deleted`: `QGraphicsScene.clear()` distrugge gli item anche lato C++, ma il riferimento alla ROI restava in vita. Ora ogni item grafico viene verificato con `shiboken6.isValid()` prima di essere usato e la ROI viene ridisegnata dal poligono salvato dopo ogni ricostruzione della scena.
- Nuovo test di regressione sulla sequenza esatta: ROI, segmentazione, confronto affiancato, vista classi, nuova ROI.

## [1.1.0] — 2026-12-04

Nuovo motore di segmentazione del detrito: si segmenta la faccia illuminata di ogni clasto, non più blob di texture o macchie scure.

### Cambiato

- **Modalità `debris` riscritta.** Scala dei clasti stimata dall'immagine (curva granulometrica morfologica: apertura progressiva della maschera delle superfici chiare, raggio a cui l'area si dimezza); kernel e semi del watershed proporzionali a quella scala. `blob_min_sigma`/`blob_max_sigma` non sono più il raggio dei kernel, ma la finestra di plausibilità della stima.
- **Facce illuminate** con white top-hat di raggio ≈ 3 × raggio tipico, invariante rispetto ai gradienti di illuminazione della scena.
- **Fessure e spigoli distinti.** La maschera delle zone scure viene aperta con un disco proporzionale alla scala: una fessura fra due clasti è un'ombra larga, uno spigolo fra due facce è un'ombra sottile. Solo le fessure tagliano la maschera dei clasti.
- **Un seme per clasto** dai massimi della distanza dal bordo, con altezza rapportata al raggio della singola componente (non un valore globale).
- **Fusione delle pieghe.** Due etichette adiacenti vengono fuse se il confine non è una depressione (luminosità del confine / luminosità del clasto più scuro ≥ 0,78) e l'unione resta convessa (solidità ≥ 0,88).
- **Ombra propria, non ombra portata.** A ogni clasto si aggiunge solo l'ombra entro 0,55 × raggio equivalente lungo la direzione opposta alla luce. Le ombre portate restano fuori dal conteggio.
- Il filtro di confidenza sul bordo resta come controllo finale (soglia 0,33) e non è più il criterio principale di selezione.

### Aggiunto

- **Direzione della luce stimata dai dati**: 24 azimuth, si massimizza la sovrapposizione fra facce illuminate spostate e ombra; sotto affidabilità 0,12 si usa la convenzione luce da sinistra-alto e la cosa viene dichiarata.
- **Mappa delle classi** per pixel (sfondo, clasto, ombra, vegetazione) e casella **Classi** nella barra del canvas, con legenda nei tooltip.
- `segment_debris_scene()`, `segment_blocks_detail()` e `SegmentationResult`: etichette + classi + diagnostica (azimuth, affidabilità, frazioni di ombra e vegetazione, rapporto ombra propria / faccia illuminata).
- Nuovo modulo `fragmind/core/scene.py` con il modello fisico della scena.
- La segmentazione salva nel registro del progetto anche il blocco `scene` con la diagnostica.
- 7 nuovi test sul modello di scena (luce nota, un'etichetta per clasto, ombre portate escluse, vegetazione esclusa, classi mutuamente esclusive): suite a **68 test**.

### Corretto

- Le ombre portate non fondono più più clasti in un'unica etichetta gigante (era il caso delle zone d'ombra delle falde in pieno sole).
- I clasti angolari non vengono più spezzati in due per effetto dello spigolo fra due facce illuminate.

## [1.0.0] — 2026-12-04

Prima release pubblica.

### Aggiunto

- Modalità di segmentazione **Detrito UAV** (`debris`): maschere di esclusione per vegetazione (ExG, tonalità, saturazione, chiome scure), neve (superfici ampie, chiare, neutre e prive di texture) e cielo; correzione illuminazione con fondo gaussiano e CLAHE; marcatori Laplacian of Gaussian multi-scala (σ 5–20 px); watershed sul gradiente; filtro area assoluta (80 px²) e area massima (8 %).
- **Filtro di confidenza sul bordo** (`min_boundary_edge`, default 0,33): gradiente medio normalizzato lungo il contorno dell'etichetta, con soglia scalata dal fattore di riduzione. Tarato sui 308 clasti SAM di DJI_0298: rimuove il 5,6 % delle etichette senza perdere nessuno dei 177 clasti verificati abbinati.
- **ROI disegnata dall'utente**: poligono in pixel originali, persistito in SQLite (schema 2), inclusione per centroide; statistiche, granulometria, indici, CSV/Excel e report filtrati. Sezione "2.1 Area di interesse (ROI)" nel PDF.
- Progetti locali `*.fragmind` con SQLite, copie immutabili degli originali, maschere, export, report e cronologia eventi.
- Importazione JPG, PNG, TIFF 8/16 bit e multi-canale con hash SHA-256.
- Quattro modalità classiche aggiuntive: `auto`, `edges`, `threshold`, `contours`, con fallback automatico alla soglia quando il detrito riempie l'inquadratura.
- Correzione manuale delle maschere: pennello, gomma, nuovo blocco, eliminazione, unione, divisione con linea, numerazione, undo/redo.
- Calibrazione metrica a due punti (mm, cm, m) con incertezza dichiarata.
- Morfometria 2D, granulometria per numero e per area con tre fit, analisi spaziale con Moran's I, nove indicatori di frammentazione, correlazioni, confronto tra depositi.
- Export CSV, Excel multi-foglio, GeoJSON e CSV georeferenziato; report PDF con metodologia, limitazioni, allegati e cronologia.
- Elaborazione in background con `QThread`, avanzamento, annullamento, autosave e log.
- Self-test end-to-end (`--self-test`) e suite pytest (61 test).

### Corretto

- Modalità `auto`: la ricostruzione dello sfondo non trovava sfondo su depositi a pieno campo e produceva 14–16 regioni fuse; ora passa alla soglia di intensità quando il foreground supera il 90 %.
- Sfocatura predefinita da 5 a 3 px: con 5 px le fessure di 4–8 px venivano chiuse e un blocco raggiungeva 82.486 px.
- Modalità `contours`: riempimento dei buchi da O(componenti × pixel) a bounding box per componente (da 126 s a 2,7 s su 593 componenti).
- Tabelle PDF: intestazioni illeggibili (testo scuro su fondo teal) e colonne troncate nell'allegato A.
- Canvas ROI: crash su poligono incompleto durante il primo clic.

### Validazione

- 99 immagini UAV in 16 siti: maschere su tutte, segmentazione a 4 MP su 16 immagini (114.530 clasti, mediana 13,1 s).
- 6 tile annotati: precision pixel 0,980, recall 0,982, IoU 0,962.
- Foto reale CC0 di graniglia: 605 blocchi, D50 14,37 mm per numero, asse maggiore mediano 19,54 mm contro ~20 mm dichiarati, fit log-normale R² 0,992.
- DJI_0298: recall @10 px 0,581, precision @10 px 0,108, 177/177 clasti verificati conservati.

[2.1.0]: RELEASE_NOTES_v2.1.0.md
[2.0.0]: RELEASE_NOTES_v2.0.0.md
[1.1.1]: RELEASE_NOTES_v1.1.1.md
[1.1.0]: RELEASE_NOTES_v1.1.0.md
[1.0.0]: RELEASE_NOTES_v1.0.0.md
