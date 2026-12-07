# FRAGMIND 2.0.0 — Mappatura manuale dei blocchi

Riscrittura completa dell'applicazione: non si segmenta più automaticamente. L'operatore traccia i singoli blocchi e il software misura il poligono chiuso.

## Cosa cambia

- **Dato primo = poligono manuale** (vertici in pixel), salvato nello schema SQLite 3. Le misure sono derivate e ricalcolabili.
- **Calibrazione GSD a due punti** invariata; senza calibrazione nessuna scala metrica viene inventata.
- **ROI** disegnata dall'operatore per limitare le statistiche.
- **Vertici** con chiusura magnetica sul primo, **Pennello** con semplificazione Douglas-Peucker, **Seleziona**, **Cancella**.
- **Undo/redo** per singolo vertice, striscia di pennello, chiusura e cancellazione.
- **Regolazioni immagine** di esposizione, contrasto e nitidezza in qualsiasi momento, senza modificare i pixel o le misure.
- **Tabella dei blocchi** con area, D_eq, a, b, c, arrotondamento, classe Powers/Folk, sfericità e classe Folk.
- **Riepilogo ROI** con media, mediana, moda, DS, minimo, massimo, classi modali, matrice areale e spazio interblocco.
- **Report PDF** con immagine e poligoni numerati, grafici, tabelle, metodo, riferimenti e allegati.
- **CSV/Excel** con misure metriche e in pixel, classi, matrice e poligoni.

## Definizioni

- a = lato maggiore del rettangolo minimo orientato
- b = lato minore del rettangolo minimo orientato
- c = diametro minimo di Feret (spessore apparente 2D)
- D_eq = 2·sqrt(A/π)
- Sfericità = (b·c/a²)^(1/3), classi Folk
- Arrotondamento = stima di Wadell (media dei raggi di spigolo / raggio inscritto), classi Powers/Folk
- Matrice = frazione areale della ROI non coperta dai blocchi


## Limiti

Misure 2D apparenti; il vero spessore 3D non è visibile in una singola proiezione. La matrice comprende ombre, fondo e materiale fine e non è una composizione mineralogica. I 308 record `source=SAM` di DJI_0298 restano la verità di riferimento della 1.0 e non sono una validazione della 2.0.

## Verifiche

- `pytest`: 31 test superati.
- Self-test: progetto SQLite, poligoni, statistiche, CSV, Excel, PDF e finestra Qt offscreen.
