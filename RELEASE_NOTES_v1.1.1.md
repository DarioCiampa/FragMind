# FRAGMIND 1.1.1 — Windows x64

Correzione del crash nella vista immagine:

    RuntimeError: libshiboken: Internal C++ object
    (PySide6.QtWidgets.QGraphicsPathItem) already deleted

## Cosa succedeva

Dopo aver disegnato una ROI, la prima segmentazione (e poi ogni passaggio al
confronto affiancato) sollevava l'errore: `QGraphicsScene.clear()` distrugge
gli item grafici anche lato C++, ma il riferimento Python alla ROI restava in
vita e veniva toccato alla ricostruzione della scena. La vista restava
bloccata e le azioni successive ripetevano l'eccezione.

## Cosa è cambiato

- Ogni item grafico (ROI, overlay, cursore pennello, marcatori temporanei)
  viene verificato con `shiboken6.isValid()` prima di essere usato; se il
  lato C++ è già stato distrutto viene ricreato o ignorato.
- La ROI viene ridisegnata dal poligono salvato dopo ogni ricostruzione
  della scena (segmentazione, confronto, cambio immagine).
- Test di regressione sulla sequenza esatta: ROI → segmentazione → confronto
  → vista classi → nuova ROI.

## Verifiche

- 68 test automatici, tutti passati.
- Sequenza del crash riprodotta offscreen sulla finestra principale: 12
  blocchi, ROI ancora visibile dopo la segmentazione, confronto acceso e
  spento, vista classi attiva, nessuna eccezione.
- Self-test dell'eseguibile: rc=0, SELF-TEST OK (versione 1.1.1), 21 blocchi,
  D50 = 7.626 cm, 3/3 fit, Moran's I = 0.3713, Excel e PDF validi, finestra
  Qt costruita e chiusa.

## File

| file | byte | SHA-256 |
| --- | --- | --- |
| `FRAGMIND.exe` | 22.239.104 | vedi ZIP |
| `FRAGMIND_1.1.1_windows_x64.zip` | 177.295.171 | `627bed48f47c1253ea26e23ac75825fb1dd4064a652aa7d2d34d7fa1cfd4c98a` |

## Installazione

Sostituisci l'intera cartella `FRAGMIND` con quella dello ZIP (non copiare
solo l'exe: `_internal` cambia con la build). La cartella `%LOCALAPPDATA%\
FRAGMIND` contiene progetti e log e non va cancellata.
