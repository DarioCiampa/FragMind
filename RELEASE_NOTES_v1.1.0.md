# FRAGMIND 1.1.0 — Windows x64

Seconda release di **FRAGMIND — Rock Fragmentation Analyzer**: analisi offline di detrito roccioso da fotografie digitali e immagini UAV, solo CPU.

Questa versione riscrive la segmentazione del detrito. Non si cercano più "macchie" o blob di texture: si segmenta la **faccia illuminata** di ogni clasto, si distingue una **fessura** da uno **spigolo**, e si separa l'**ombra propria** (che appartiene al clasto) dall'**ombra portata** (che non gli appartiene). È il cambiamento che elimina le etichette giganti nate dall'ombra e i clasti spezzati in più pezzi.

## Asset

| File | Dimensione | SHA-256 |
|---|---|---|
| `FRAGMIND_1.1.0_windows_x64.zip` | 177.296.050 byte (169 MiB) | `c7346b9a94501d851c0e018930ea691c85df7c1ae3b073142d36afc42dc8162e` |

Lo ZIP contiene la build **onedir** completa: `FRAGMIND.exe`, `_internal/`, README, guida rapida, verifica tecnica, dataset, changelog, licenza e descrizione completa. 1.478 file.

> Non è il solo eseguibile: estrai **tutta** la cartella `FRAGMIND` e avvia `FRAGMIND.exe` da lì. Spostare solo il `.exe` non funziona.

## Novità

- **Segmentazione per facce illuminate.** White top-hat di raggio proporzionale ai clasti: misura il contrasto locale, quindi è insensibile ai gradienti di illuminazione della scena. La scala dei clasti è **stimata dall'immagine** (curva granulometrica morfologica), non più un numero fisso di pixel.
- **Fessure distinte dagli spigoli.** La maschera delle zone scure viene aperta con un disco proporzionale alla scala: una fessura fra due clasti è un'ombra larga, uno spigolo fra due facce è un'ombra sottile. Solo le fessure separano i clasti, quindi le pietre angolari non vengono più divise a metà.
- **Un seme per clasto**, dai massimi della distanza dal bordo rapportati al raggio della singola componente, e **fusione delle pieghe**: due etichette adiacenti si uniscono se il confine non è una depressione e l'unione resta convessa.
- **Ombra propria, non ombra portata.** A ogni clasto si aggiunge solo l'ombra entro una frazione del suo raggio, misurata lungo la direzione opposta alla luce. Le ombre proiettate sul terreno restano fuori dal conteggio.
- **Direzione della luce stimata dai dati**: 24 direzioni, si massimizza la sovrapposizione fra facce illuminate spostate e ombra. Se la stima è debole si usa la convenzione luce da sinistra-alto e la cosa viene dichiarata.
- **Vista `Classi`**: casella nella barra del canvas che colora la scena come l'ha interpretata l'app — giallo = clasto, blu = ombra, verde = vegetazione. La diagnostica (azimuth, affidabilità, frazioni di ombra e vegetazione) viene salvata nel registro del progetto.
- Suite di test portata a **68 test**, con 7 nuovi test sul modello di scena (luce nota, un'etichetta per clasto, ombre portate escluse, vegetazione esclusa, classi mutuamente esclusive).

## Cosa cambia nell'uso

- I parametri **σ minimo / σ massimo** non sono più il raggio dei kernel: definiscono la finestra di plausibilità della scala stimata. Se la stima automatica non è possibile, σ massimo diventa il raggio di riferimento.
- L'area misurata è la **proiezione del clasto**: faccia illuminata più fianco in ombra. Non è l'ingombro dell'ombra portata.
- Un clasto **interamente in ombra** non ha una faccia illuminata e non viene contato: la vista `Classi` mostra dove accade. Su scene con ombre molto estese il conteggio è quindi prudente.

## Requisiti

- Windows 10/11 a 64 bit.
- CPU (nessuna GPU, nessun CUDA).
- Circa 500 MB di spazio dopo l'estrazione.
- Nessun bisogno di Python, internet o account.

L'eseguibile non è firmato: al primo avvio Windows SmartScreen può chiedere una conferma (*Ulteriori informazioni → Esegui comunque*).

## Verifica dell'installazione

Da terminale, nella cartella estratta:

```powershell
.\FRAGMIND.exe --self-test --self-test-report exe_selftest.json
Get-Content exe_selftest.json
```

Esito atteso: `rc=0`, `SELF-TEST OK`, versione 1.1.0, 21 blocchi, D50 = 7,626 cm, 3/3 fit, maschera riaperta identica, Excel e PDF validi, finestra Qt costruita e chiusa.

## Limiti da leggere prima dell'uso

FRAGMIND misura **proiezioni 2D**: non stima volumi né masse. Senza calibrazione a due punti le misure restano in pixel. La separazione fra ombra propria e ombra portata è un'approssimazione geometrica, non una ricostruzione 3D: con il sole molto basso una parte dell'ombra portata può essere attribuita al clasto. Il nuovo motore ha test dedicati sul modello di scena ma **non** una nuova validazione su clasti annotati: i valori di DJI_0298 citati in `VERIFICA_TECNICA.txt` restano quelli della versione 1.0. Dettagli in `docs/DESCRIZIONE_COMPLETA.md` e `VERIFICA_TECNICA.txt`.

## Privacy

Nessuna connessione di rete, nessuna telemetria: immagini, progetti e report restano sul computer.
