# Dataset e validazione

## DJI_0298

Il file CSV DJI_0298 contiene record con campi `source` diversi. Solo i **308 record `source=SAM`** sono considerati verità di riferimento e restano attribuiti alla versione **FRAGMIND 1.0**, che li ha usati per la validazione della segmentazione automatica.

Non sono una validazione di FRAGMIND 2.1:

- la 2.1 non esegue segmentazione automatica;
- il dato primo è il poligono tracciato manualmente;
- un confronto con i 308 record SAM richiederebbe un'annotazione manuale indipendente, con criteri di inclusione dichiarati;
- eventuali numeri derivati dai 308 record vanno citati come risultati della 1.0, mai come prestazione del motore manuale 2.1.

## Fixture reali anonimizzate

`tests/fixtures/validation_sites.json` contiene tre siti (Meneuve, Tartaruga,
PlanaVal) con soli poligoni, ROI e dimensioni immagine. Non contiene foto,
coordinate o percorsi personali. Serve a verificare la matrice esatta:
10,50 / 22,04 / 16,78%.

Il **16,78% di PlanaVal** è la matrice delle **139 poligoni** della fixture. Il
valore **11,4%** riportato in un report sulla foto DJI_0610 deriva da un
tracciamento diverso (**95 blocchi**) e da una ROI diversa: non è una
regressione dello stesso dato e i due numeri non sono confrontabili senza
parità di poligoni, ROI e criteri di inclusione. La matrice è una proprietà del
singolo tracciamento, non un valore univoco del sito.

## Immagini di prova

La suite usa immagini sintetiche per geometria, progetto, export e report. Il
self-test crea un'immagine sintetica con quattro poligoni noti e verifica area,
L/W, Riley, arrotondamento, matrice, SQLite, CSV, Excel, PDF e finestra Qt
offscreen.

Per una validazione scientifica della 2.1 servono:

1. immagini UAV con risoluzione e calibrazione note;
2. un protocollo di tracciamento scritto (criteri di bordo, inclusione di ombre, blocchi occlusi);
3. più operatori indipendenti e una misura di accordo (per esempio differenze di area e classi);
4. un confronto con misure manuali di riferimento, non con la segmentazione automatica 1.0.

## Nota

Le misure di FRAGMIND 2.1 sono proiezioni 2D apparenti. Il dataset non contiene una verità 3D dei blocchi e nessuna stima volumetrica viene prodotta.
