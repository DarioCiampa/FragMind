# Sicurezza

FRAGMIND è un'applicazione desktop offline: non espone servizi di rete e non
invia immagini o misure all'esterno.

## Segnalazioni

Apri una issue privata o contatta i maintainer del repository. Non pubblicare
dettagli sfruttabili prima della correzione.

## Ambito

- Esecuzione di codice da file di progetto o immagini non fidati.
- Path traversal durante importazione o esportazione.
- Difetti nelle dipendenze (PySide6/Qt, OpenCV, NumPy, SciPy, Shapely,
  ReportLab, openpyxl).

Non sono considerati vulnerabilità la mancanza di firma dell'eseguibile, il
prompt SmartScreen di Windows o l'assenza di sandbox: sono limiti noti e
documentati.
