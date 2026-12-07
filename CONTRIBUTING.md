# Contribuire a FRAGMIND

## Prima di aprire una pull request

1. Apri una issue che descriva il problema o la proposta.
2. Non inserire immagini di campo, progetti `.fragmind`, percorsi personali o
   dati non ridistribuibili.
3. Aggiungi o aggiorna un test automatico per ogni correzione scientifica.
4. Esegui:

```bash
QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg python -m pytest -q
ruff check .
```

## Regole scientifiche

- Il dato primo è il poligono tracciato dall'operatore.
- Non inferire il terzo asse dal Feret minimo.
- Ogni parametro del report deve avere una chiave in `references.bib` con
  `verified` compilato.
- Non modificare i test di accettazione per far passare una modifica: se un
  valore atteso cambia, spiega perché e aggiorna la fonte.
- I valori di arrotondamento restano provvisori finché la validazione P0.4 non
  è completa.

## Stile

Codice, commenti e messaggi di commit in inglese; interfaccia e report in
italiano. Usa `ruff format` e mantieni le dipendenze già presenti.
