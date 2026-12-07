# SPDX-License-Identifier: GPL-3.0-or-later
"""Testi metodologici e riferimenti della mappatura manuale dei blocchi."""

from __future__ import annotations

METHOD_TEXT = """\
FRAGMIND 2.1 è uno strumento di mappatura manuale: l'operatore traccia il
perimetro di ogni blocco visibile nell'immagine e il software calcola le
grandezze geometriche del poligono chiuso. Non viene eseguita alcuna
segmentazione automatica, non viene inventata alcuna scala e non viene stimato
il volume dei blocchi.

Il flusso è deliberatamente lineare:
1. l'immagine originale viene copiata nel progetto e conservata senza modifiche;
2. la scala metrica è calibrata con due segmenti ortogonali di distanza nota;
3. si disegna la ROI, cioè l'area entro cui si leggono le statistiche;
4. si tracciano i blocchi con lo strumento Vertici o Pennello, con chiusura
   magnetica del primo e dell'ultimo vertice;
5. ogni sovrapposizione viene classificata come «Sopra», «Sotto» o «Errore»;
6. ogni blocco chiuso viene riempito e numerato in un punto interno;
7. la tabella riporta area, diametro equivalente, L, W, Riley, arrotondamento,
   raggio inscritto e affidabilità;
8. il report PDF raccoglie immagini, grafici, tabelle, metodologia e riferimenti.

Le regolazioni di esposizione, contrasto e nitidezza sono puramente visive:
non modificano i pixel originali e non entrano nelle misure. Possono essere
cambiate in qualsiasi momento, anche mentre si traccia un blocco.
"""

CALIBRATION_TEXT = """\
La calibrazione richiede due segmenti ortogonali con distanza reale nota. Il
fattore px/mm è distanza in pixel / distanza reale in millimetri; la
risoluzione al suolo (GSD) è il suo inverso, espresso in cm/pixel. Il secondo
segmento misura l'anisotropia della proiezione: se le due scale differiscono,
il report dichiara il rapporto e propaga l'incertezza maggiore. Senza
calibrazione valida nessuna scala metrica viene assunta: aree, lunghezze e
diametri restano in pixel e il report lo dichiara.

L'incertezza di scala combina in quadratura l'incertezza dei clic, quella della
distanza reale e l'anisotropia. Si propaga una volta sulle lunghezze e due
volte sulle aree. La calibrazione è salvata per singola immagine e può essere
rifatta o rimossa in qualsiasi momento.
"""

TRACING_TEXT = """\
Il dato primo di ogni blocco è il poligono tracciato dall'operatore, non una
maschera automatica. Lo strumento Vertici aggiunge un vertice a ogni clic e
collega automaticamente i vertici; quando il cursore si avvicina al primo
vertice, la chiusura magnetica lo aggancia e chiude il poligono. Lo strumento
Pennello segue il bordo a mano libera; il tracciato viene semplificato con
Douglas-Peucker per eliminare il rumore di pixel. In entrambi i casi l'area
interna viene riempita e il numero del blocco compare in un punto interno al
poligono visibile.

Ctrl+Z annulla l'ultimo vertice o l'ultima striscia di pennello; Ctrl+Y li
ripete. La chiusura di un blocco è anch'essa annullabile: l'undo riapre il
tracciato. Lo strumento Cancella elimina un blocco con un clic; Seleziona
permette di leggerne i valori nella tabella. Gli ID non vengono rinumerati
automaticamente: gli eventuali buchi sono dichiarati nel report e possono
essere compattati con un comando esplicito.
"""

MORPHOMETRY_TEXT = """\
Tutte le misure sono proiezioni 2D apparenti, in pixel dell'immagine
originale; la conversione metrica avviene solo in visualizzazione e report.
Il poligono di riferimento per le misure derivate è la parte visibile: se un
blocco è occluso, l'area sottratta non entra nelle statistiche.

- Area A: area del poligono con la formula di Gauss.
- Perimetro P: somma delle lunghezze dei lati chiusi.
- Diametro equivalente Deq = 2·sqrt(A/pi).
- L: diametro di Feret massimo, cioè la massima distanza tra due punti del
  contorno. W: diametro di Feret minimo, la minima distanza tra due rette
  parallele che contengono il poligono.
- Di: diametro del cerchio inscritto massimo; Dc: diametro del cerchio
  circoscritto minimo. La sfericità di proiezione di Riley è sqrt(Di/Dc).
- Circolarità = 4·pi·A/P²; solidità = A/area dell'inviluppo convesso;
  convessità = perimetro dell'inviluppo/perimetro; allungamento = W/L.
- Rettangolo minimo orientato: si calcola con i calibri rotanti (Toussaint
  1983); i suoi lati sono riportati come diagnostica, non come assi 3D.

Il terzo asse non è misurabile in una singola proiezione. Eventuali valori di
c provenienti da misura di campo o da DSM vanno importati esplicitamente come
c_esterno; solo allora è lecito calcolare la sfericità di Krumbein.
"""

ROUNDNESS_TEXT = """\
L'arrotondamento segue la definizione di Wadell (1932): si cercano gli spigoli
del contorno, si misura il raggio di curvatura locale e si divide la loro media
per il raggio R del cerchio inscritto massimo. R si ottiene dalla distance
transform del poligono rasterizzato alla risoluzione originale; i raggi locali
si stimano con un fit geometrico di cerchio su una finestra adattiva.

L'approccio è ispirato all'arrotondamento per geometria discreta di Roussillon
et al. (2009), che calcolano l'indice di Wadell su contorni digitali. FRAGMIND
non riproduce il loro algoritmo: usa un'apertura morfologica vettoriale e
confronta l'area persa con quella attesa per uno spigolo di raggio noto. Il
fattore del 42% del raggio inscritto usato per l'apertura è una scelta
implementativa di FRAGMIND, non un parametro pubblicato da Roussillon et al.
Lo stimatore locale resta nel report solo come controllo diagnostico.

Le classi verbali sono quelle di Powers (1953): molto angoloso <0,17;
angoloso 0,17–0,25; sub-angoloso 0,25–0,35; sub-arrotondato 0,35–0,49;
arrotondato 0,49–0,70; ben arrotondato >=0,70. I valori inferiori a 0,12 sono
fuori scala e vengono etichettati come tali, non come «molto angolosi». Per
blocchi con raggio inscritto inferiore alla soglia dichiarata il valore è
«n/d»: la risoluzione non basta per uno spigolo affidabile. Le medie di
arrotondamento si calcolano sulla scala logaritmica ρ di Folk (1980), mai come
media aritmetica dei valori grezzi.
"""

SPHERICITY_TEXT = """\
La sfericità riportata è quella di proiezione di Riley (1941):
Psi_p = sqrt(Di/Dc), con Di diametro del cerchio inscritto massimo e Dc
diametro del cerchio circoscritto minimo. Per un cerchio vale 1; per una forma
allungata diminuisce. È una misura 2D e non va presentata come sfericità 3D.

La sfericità di Krumbein (1941), Psi = (b·c/a²)^(1/3), richiede tre assi
indipendenti. In una singola proiezione c non è osservabile: il Feret minimo
è collineare con un lato dell'inviluppo convesso e coincide quasi sempre con
W. Per questo motivo Krumbein non viene calcolato dal Feret minimo; compare
solo se l'utente importa un c_esterno documentato. Non vengono applicate
classi di sfericità senza quella condizione.
"""

MATRIX_TEXT = """\
La matrice è lo spazio della ROI non coperto dai poligoni visibili dei blocchi.
È una frazione areale e comprende, oltre al materiale fine, le ombre, il fondo
e le superfici non mappate: non è una composizione mineralogica né una
porosità. Viene calcolata con geometria esatta (Shapely):
matrice = 1 − area(unione visibile ∩ ROI) / area(ROI). L'area della ROI deriva
dal poligono, mai da una rasterizzazione.

Le sovrapposizioni tra blocchi sono prima classificate come profondità
(«Sopra»/«Sotto») o come errore di tracciamento («Errore»); le statistiche
usano solo la parte visibile, così la copertura non supera mai la somma delle
aree. Il report elenca le coppie sovrapposte e la decisione presa; la CI
fallisce se resta una frazione non risolta superiore allo 0,5%.

Lo spazio interblocco è la distanza minima bordo-bordo tra ciascun blocco e il
blocco più vicino, misurata sui poligoni visibili. Media, mediana, minimo e
massimo descrivono quanto i blocchi sono separati o a contatto. Distanze
inferiori a un pixel sono riportate come «< risoluzione», non come numero. Se
la maggior parte dei blocchi risulta a contatto, il valore descrive il criterio
con cui sono stati tracciati i bordi, non una distanza fisica tra i clasti.
"""

REPRODUCIBILITY_TEXT = """\
Ogni progetto conserva le immagini originali, i poligoni tracciati, la
calibrazione, la ROI, le misure in pixel e la cronologia degli eventi. Il
report PDF riporta data, versione, hash dell'immagine, calibrazione e criteri
di inclusione, consentendo di ripetere la lettura. Le elaborazioni sono locali
e offline: nessun dato viene inviato all'esterno.
"""

LIMITATIONS = [
    "Le misure sono bidimensionali e apparenti: area, L, W e diametro equivalente si riferiscono alla proiezione dell'immagine.",
    "Il terzo asse non è osservabile in una singola proiezione; senza c_esterno non si calcolano né Krumbein né i diagrammi a tre assi.",
    "La sfericità di Riley descrive l'equidimensionalità della forma vista, non una sfera 3D.",
    "L'arrotondamento è una stima di Wadell da contorno: dipende dalla risoluzione e non è classificabile sotto la soglia dichiarata di raggio inscritto.",
    "Il tracciamento manuale è soggettivo: bordi coperti, ombre e vegetazione possono essere inclusi o esclusi in modo diverso da operatori diversi.",
    "La matrice areale comprende ombre, fondo e materiale fine: non è una stima della composizione o della porosità.",
    "La calibrazione a due segmenti introduce un'incertezza che dipende dalla precisione dei clic, dalla distanza reale e dall'anisotropia della proiezione.",
    "Blocchi occlusi, parzialmente fuori dall'inquadratura o fusi con altri possono essere sotto- o sovra-rappresentati; la distribuzione è areale e favorisce i blocchi grandi.",
    "Le classi di Powers sono state definite su granuli e ciottoli: l'applicazione a blocchi grandi o a forme molto irregolari è descrittiva, non normativa.",
    "Il confronto tra immagini è valido solo con risoluzione, illuminazione, calibrazione e criteri di tracciamento comparabili.",
]

REFERENCES = [
    "Wadell, H. (1932). Volume, shape, and roundness of rock particles. Journal of Geology, 40, 443–451.",
    "Wadell, H. (1933). Sphericity and roundness of rock particles. Journal of Geology, 41, 310–331.",
    "Powers, M. C. (1953). A new roundness scale for sedimentary particles. Journal of Sedimentary Petrology, 23(2), 117–119.",
    "Folk, R. L. (1955). Student operator error in determination of roundness, sphericity and grain size. Journal of Sedimentary Petrology, 25(4), 297–301.",
    "Folk, R. L. (1980). Petrology of Sedimentary Rocks. Hemphill Publishing, Austin. hdl:2152/22930.",
    "Riley, N. A. (1941). Projection sphericity. Journal of Sedimentary Petrology, 11(2), 94–97.",
    "Krumbein, W. C. (1941). Measurement and geological significance of shape and roundness of sedimentary particles. Journal of Sedimentary Petrology, 11(2), 64–72.",
    "Sneed, E. D., Folk, R. L. (1958). Pebbles in the lower Colorado River, Texas: a study in particle morphogenesis. Journal of Geology, 66(2), 114–150.",
    "Toussaint, G. T. (1983). Solving geometric problems with the rotating calipers. Proceedings of IEEE MELECON, Athens.",
    "Freeman, H., Shapira, R. (1975). Determining the minimum-area encasing rectangle for an arbitrary closed curve. Communications of the ACM, 18(7), 409–413.",
    "Roussillon, T., Piégay, H., Sivignon, I., Tougne, L., Lavigne, F. (2009). Automatic computation of pebble roundness using digital imagery and discrete geometry. Computers & Geosciences, 35, 1992–2000.",
    "Barrett, P. J. (1980). The shape of rock particles, a critical review. Sedimentology, 27(3), 291–303.",
    "Blott, S. J., Pye, K. (2008). Particle shape: a review and new methods of characterization and classification. Sedimentology, 55(1), 31–63.",
    "ISO 9276-6:2008. Representation of results of particle size analysis — Part 6: Descriptive and quantitative representation of particle shape and morphology.",
    "ISO 13322-1:2014. Particle size analysis — Image analysis methods — Part 1: Static image analysis methods.",
]
