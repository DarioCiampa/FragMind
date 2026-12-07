# Validazione 2.1

## Matrice esatta

Formula: `1 − area(unione dei poligoni visibili ∩ ROI) / area(ROI)`, con Shapely
e area della ROI dal poligono.

| Sito | N | Matrice esatta | Area doppia / somma aree |
|---|---:|---:|---:|
| Meneuve | 86 | 10,503 % | 8,711 % |
| Tartaruga | 109 | 22,043 % | 3,219 % |
| PlanaVal | 139 | 16,776 % | 2,986 % |

I valori attesi 10,50 / 22,04 / 16,78 % sono verificati con tolleranza ±0,05
punti in `tests/test_p0_geometry.py`. Un caso sintetico di quadrati noti
verifica l'errore < 0,001 % e l'invariante copertura ≤ somma delle aree.

Il 16,78% di PlanaVal si riferisce ai **139 poligoni** della fixture. Un report
sulla foto DJI_0610 con **95 blocchi** ha dato 11,4%: la differenza dipende dal
tracciamento e dalla ROI, non da una regressione del calcolo. La matrice è
specifica del singolo insieme di poligoni e non va confrontata tra tracciamenti
diversi senza dichiararne la popolazione.

## Arrotondamento

Stimatore: apertura morfologica vettoriale **ispirata** all'approccio per
geometria discreta di Roussillon et al. (2009), con ricampionamento Chaikin
corner-preserving e raggio inscritto R. Il fattore del 42% del raggio inscritto
è una scelta implementativa di FRAGMIND, non un parametro pubblicato da
Roussillon et al. La suite sintetica usa un quadrato con
angoli circolari di raggio noto, cinque valori r/R (0,1–0,9), cinque scale
(R = 8–80 px) e tre densità di vertici (8, 16, 48 per arco di 90°), senza
rumore. Errore medio e massimo < 0,05; pendenza log–log < 0,1.

Pendenza log–log di arrotondamento vs larghezza/2 sulle fixture reali:

| Sito | Prima (2.0) | Dopo (2.1) |
|---|---:|---:|
| Meneuve | −0,75 | 0,27 |
| Tartaruga | −0,86 | 0,23 |
| PlanaVal | −0,80 | 0,13 |

La pendenza è stata ridotta ma non è nulla. La causa residua è il rumore di
clic: con ±1,5 px indipendenti su un contorno denso lo stimatore di apertura
resta distorto verso il basso (valori tipici 0,004–0,05 a R = 32 px). Per questo
la 2.1.0 è una **pre-release** e le classi di arrotondamento non vanno usate per
interpretazioni geologiche. I valori <0,12 sono etichettati «fuori scala».

## Sovrapposizioni

Le decisioni «Sopra», «Sotto» ed «Errore» sono testate in
`tests/test_p0_geometry.py`; le statistiche usano `visible_polygon`. La CI
fallisce se la frazione di sovrapposizione non risolta supera 0,5 % (test da
collegare alle fixture quando saranno disponibili coppie reali annotate).

## Calibrazione

Due segmenti ortogonali; l'incertezza combina in quadratura clic, distanza reale
e anisotropia. Le lunghezze hanno incertezza 1×, le aree 2×. I test in
`tests/test_calibration.py` verificano GSD, anisotropia e propagazione.

## Cosa non è validato

- Il rumore di clic e la variabilità tra operatori.
- La classificazione Wentworth/Blair e i diagrammi a tre assi senza `c_esterno`.
- Il confronto con foto-setacciatura o con misure di campo indipendenti.
- L'uso su immagini non ortorettificate con pendenza > 30°.
