# FRAGMIND 2.1.0 — pre-release

Correzioni scientifiche e report 2.1.

## In evidenza

- Matrice esatta con Shapely: 10,50 / 22,04 / 16,78 % sulle tre fixture.
- Sovrapposizioni Sopra/Sotto/Errore; statistiche solo sulla parte visibile.
- L/W di Feret e Riley al posto di c e Krumbein inferiti.
- Calibrazione a due segmenti ortogonali con GSD e anisotropia.
- Statistiche complete con bootstrap e moda KDE.
- Report con ritaglio ROI, istogrammi log e bibliografia verificata.
- Classificazione granulometrica Udden–Wentworth/Blair & McPherson e Folk
  (1980) con grafico della distribuzione per numero e per area proiettata.

## Correzioni di questa build (7 dicembre 2026)

- Percorsi personali rimossi da progetto, cronologia, Excel e PDF; import e
  migrazione conservano solo il nome del file.
- Figura della ROI leggibile: numeri scalati sul ritaglio, disegno 1:1 e
  etichette non sovrapposte.
- Bibliografia corretta: `Piégay` non è più troncato, Riley 1941 è 94–97,
  Toussaint 1983 è presente e Barrett 1980 non è più usato per la calibrazione.
- Classi granulometriche allineate a USGS SIR 2019-5073; popolazioni dei
  grafici dichiarate; spazio interblocco sotto 1 px riportato come
  `< risoluzione`.
- Intestazioni non più orfane a fondo pagina e pagina delle limitazioni senza
  salto forzato.

## Stato

**Pre-release.** La validazione dell'arrotondamento sotto rumore di clic ±1,5 px
non è completata: le classi di arrotondamento sono provvisorie.

## Installazione

Scaricare lo ZIP, verificare il SHA-256 pubblicato e distribuire l'intera
cartella `FRAGMIND/`. L'eseguibile non è firmato: SmartScreen può chiedere una
conferma. Non usare per decisioni geotecniche senza validazione indipendente.

## Licenza

GPL-3.0-or-later. Qt/PySide6 è LGPL: vedere `THIRD_PARTY_LICENSES.md`.
