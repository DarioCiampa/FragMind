# FRAGMIND 2.1 — descrizione completa

FRAGMIND (FRAGmentation MINing) è un'applicazione desktop offline per la
**mappatura manuale dei blocchi** su immagini UAV o fotografie di detrito.
L'operatore traccia il perimetro di ogni blocco visibile; il software misura il
poligono e produce statistiche di forma, classi descrittive, matrice areale,
grafici e report.

Non esegue segmentazione automatica, non stima volumi e non produce
granulometrie di campo. La versione 2.1.0 è una **pre-release**: la validazione
dell'arrotondamento sotto rumore di clic non è completa.

## 1. Dato primo e progetto

Il dato primo è il poligono tracciato dall'operatore, conservato in
`polygon_json`. Le misure derivate sono ricalcolabili. Il progetto è una
cartella `*.fragmind` con:

```text
project.sqlite      schema 4: metadati, immagini, blocchi, ROI, eventi
images/             copie immutabili degli originali importati
reports/            PDF generati
exports/            CSV ed Excel
LEGGIMI.txt         struttura del progetto
```

L'immagine originale non viene mai modificata. L'hash SHA-256 identifica la
copia importata. I progetti 1.x/2.0 vengono migrati; i blocchi senza poligono
non sono ridisegnabili e vanno ritracciati.

## 2. Calibrazione

Due segmenti ortogonali con distanze reali note. Il fattore `px_per_mm` e il
secondo fattore `px_per_mm_y` permettono di stimare l'anisotropia. L'incertezza
combina in quadratura clic, distanza reale e anisotropia; le lunghezze hanno
incertezza 1×, le aree 2×. Senza calibrazione le misure restano in pixel.

## 3. Tracciamento e sovrapposizioni

Strumenti: Vertici (chiusura magnetica), Pennello (semplificazione
Douglas–Peucker), Seleziona, Cancella. Undo/redo per ogni vertice, tratto,
chiusura e cancellazione.

Quando un nuovo poligono interseca uno esistente l'operatore sceglie:

- **Sopra**: il nuovo blocco vince; la parte visibile dei precedenti perde
  l'intersezione.
- **Sotto**: il nuovo blocco viene ritagliato.
- **Errore (ritaglia)**: la topologia esistente prevale e il caso è registrato.

Le statistiche usano solo `visible_polygon`. La copertura non può superare la
somma delle aree. Se la frazione di sovrapposizione non risolta supera 0,5% il
report lo segnala.

## 4. Geometria 2D

| Misura | Definizione |
|---|---|
| Area A | Area del poligono visibile (Shapely). |
| Perimetro P | Perimetro del poligono visibile. |
| L | Feret massimo. |
| W | Feret minimo. |
| D_eq | `2·sqrt(A/π)`. |
| Riley | `sqrt(Di/Dc)` con Di inscritto e Dc circoscritto. |
| Circolarità | `4πA/P²`. |
| Solidità | `A / area(convess hull)`. |
| Convessità | rapporto tra perimetro del convex hull e P. |
| Allungamento | `W/L`. |
| Spazio interblocco | distanza minima bordo-bordo; sotto la risoluzione è `< risoluzione`. |

Non si calcolano `c`, Krumbein, Zingg o il triangolo di Sneed & Folk senza un
`c_esterno` documentato. Il Feret minimo non è lo spessore 3D.

## 5. Arrotondamento

Stimatore di Wadell per apertura morfologica: si cerca il disco massimo che
entra nella forma, si misura il raggio di curvatura degli spigoli e si divide
per il raggio inscritto R. L'approccio è **ispirato** alla geometria discreta di
Roussillon et al. (2009); il fattore del 42% del raggio inscritto è una scelta
implementativa di FRAGMIND, non un parametro del paper. Prima dell'apertura il
contorno è ricampionato con Chaikin corner-preserving.

Soglia di classificabilità: R < 8 px → `n/d`. Valori < 0,12 → «fuori scala».
Classi Powers (1953) con densità normalizzata per ampiezza; non si riporta una
«classe modale».

La validazione sintetica senza rumore passa (bias < 0,05, pendenza < 0,1). Con
rumore ±1,5 px lo stimatore resta basso: i valori sono provvisori.

## 6. Statistiche

Per ogni metrica: N, mediana con IC bootstrap 2000, IQR, media aritmetica,
media geometrica, DS (n−1), min/max, D16/D50/D84, moda KDE con banda. Le
statistiche sono calcolate per numero e per area proiettata (peso = area del
blocco). La soglia D_eq è configurabile; il report mostra anche il confronto
senza soglia e la tabella degli esclusi.

## 7. Classi granulometriche

Se calibrata, la distribuzione usa D_eq in mm con i limiti Udden–Wentworth
(1922) e la suddivisione della ghiaia di Blair & McPherson (1999). Il report
confronta lo stesso dato con lo schema Folk (1980) — cinque classi di sabbia,
tre di silt, granuli, ciottoli, ciottoli grossi e massi — e mostra la
distribuzione per numero e per area proiettata in entrambi gli schemi. La
corrispondenza con la granulometria di setaccio è indicativa: D_eq è un
diametro di area proiettata.

## 8. Report ed export

Il PDF contiene: copertina, metodo con citazioni, calibrazione e incertezza,
riepilogo, percentili, per-area, classi Powers, classi granulometriche e
grafico Udden–Wentworth/Folk (se calibrata), Figura 1 ritagliata sulla ROI,
istogrammi log, ID/gap, orientazione 0–180°, tabella dei blocchi, limitazioni
e bibliografia.

CSV ed Excel riportano misure metriche e in pixel. L'Excel contiene i fogli
`Riepilogo`, `Blocchi`, `Granulometria` (se calibrata), `Classi`, `Matrice`,
`Poligoni`, `Parametri`, `Cronologia`. Il report non contiene percorsi assoluti:
import, cronologia e migrazione conservano solo il nome del file. Le Figure 3–5
usano la popolazione con soglia D_eq del riepilogo; la Figura 2 e la tabella 6
mostrano tutti i blocchi tracciati, e il report lo dichiara in didascalia. Lo
spazio interblocco sotto 1 px è riportato come `< risoluzione`.

## 9. Limiti

1. Misure 2D apparenti; nessun volume o massa.
2. Il terzo asse non è osservabile in una proiezione.
3. L'arrotondamento dipende da risoluzione e rumore di clic.
4. Il tracciamento manuale è soggettivo.
5. La matrice comprende ombre, fondo e materiale fine: non è una composizione.
6. La calibrazione a due segmenti ha un'incertezza dichiarata.
7. Le classi sono descrittive, non normative.
8. I confronti richiedono protocolli omogenei.

## 10. Dati DJI_0298

I 308 record `source=SAM` restano la verità di riferimento della versione 1.0 e
non sono una validazione del motore manuale. Un confronto richiede
un'annotazione indipendente e criteri dichiarati.

## 11. Riproducibilità e licenza

Test: `pytest` con fixture sintetiche e tre fixture anonimizzate. Bibliografia
unica in `references.bib`, ogni chiave citata e verificata. Codice
GPL-3.0-or-later; dipendenze in `THIRD_PARTY_LICENSES.md`.
