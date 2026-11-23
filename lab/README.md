# Laboratorio strategie

Qui si mettono alla prova, con dati reali e senza look-ahead, le strategie di trading trovate in giro
(video, social, libri).

```
lab/
  data/                 dati di mercato (non versionati: usare fetch_data.sh)
  strategies/
    gold_psar/          Gold Parabolic SAR (reel Instagram "92% FTMO")
      backtest.py       motore: indicatore, simulazione su M5, statistiche, challenge FTMO
      run_lab.py        tutti gli esperimenti, scrive results/
      test_psar.py      verifica del SAR contro TA-Lib
      REPORT.md         risultati e verdetto
```

| Strategia | Verdetto | Report |
|---|---|---|
| Gold Parabolic SAR | Funziona solo su H4 e grazie al trend dell'oro. Passare la fase 1 FTMO richiede mesi | [REPORT](strategies/gold_psar/REPORT.md) |
