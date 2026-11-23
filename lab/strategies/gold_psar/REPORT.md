# Gold Parabolic SAR Strategy: verifica in laboratorio

**Fonte:** reel Instagram (*zerotrade_ai*): "This gold strategy passed 92% [of FTMO challenges]".
**Data del test:** 23/11/2026.

## Verdetto in breve

**Sì, ma con riserve importanti.** Su H4 i numeri del video si replicano abbastanza bene con dati reali
(numero di trade, win rate e rapporto vincita/perdita quasi identici). Il drawdown però è più alto e
i tempi per passare la challenge sono lunghi. Soprattutto, gran parte del profitto viene dal rialzo
storico dell'oro (+127% nel campione): i long guadagnano e gli short perdono. Su timeframe più bassi
(M15, M30, H1) la strategia **non funziona**.

## Le regole (ricavate dal video)

| # | Regola | Come l'ho implementata |
|---|--------|------------------------|
| 1 | Il prezzo rompe **sopra** i puntini del SAR → **BUY** (e simmetricamente SELL) | Flip del Parabolic SAR (0.02 / 0.02 / 0.2) a chiusura candela, entrata all'**apertura della candela successiva** |
| 2 | I puntini sono lo **stop**. Rischio 1% (1.000 $ su 100K), target circa 3.000 $ | Stop = SAR in vigore all'entrata, size = 1.000 $ / distanza stop, take profit = **3R** |
| 3 | Il prezzo rompe i puntini nel verso opposto → il trade si chiude ("small win") | Lo stop **segue il SAR** (trailing), candela per candela |

Il video non dice il timeframe. H4 è l'unico che produce circa 256 trade in 2 anni (noi ne contiamo 244).

## Dati e metodo

- **Dati:** XAUUSD a 5 minuti (broker Exness, prezzi bid + spread reale), **1/12/2023 → 21/8/2026**,
  192.552 candele. In questo periodo l'oro passa da 2.042 $ a 4.630 $ (picco oltre 5.400 $ a inizio 2026).
- **Nessun look-ahead:** segnale a chiusura candela, entrata all'apertura della successiva.
- **Stop e target sono gestiti sulle candele M5**, quindi si sa quale dei due viene toccato prima.
  Se cadono nella stessa candela M5 si assume lo stop (ipotesi prudente). I gap aprono al prezzo reale.
- **Costi:** spread reale del broker. Lo stress test aggiunge slippage e commissioni.
- **Parabolic SAR verificato:** identico a TA-Lib (lo stesso di TradingView e MT5) su tutte le
  candele, inversioni comprese (`test_psar.py`).
- **Simulazione FTMO:** una challenge da 100K avviata **ogni giorno** del campione (circa 845 avvii).
  - Fase 1: +10%. Fase 2: +5%.
  - Limiti: perdita giornaliera 5%, perdita massima 10% (calcolati sull'equity con il flottante peggiore), minimo 4 giorni di trading.
  - Esiti possibili: *pass*, *fail*, oppure *open* (dati finiti prima dell'esito).

## Video vs laboratorio (H4, ultimi 2 anni: ago 2024 → ago 2026)

| Metrica | Video | Laboratorio |
|---|---|---|
| Trade | 256 | **244** |
| Win rate | 45% | **42,6%** |
| Vincita media / perdita media | 2× | **1,99×** |
| Giornata peggiore | −4% | **−2,2%** |
| Max drawdown | 4,1% | **7,1%** |
| Profitto su 100K | 28.973 $ (in sovrimpressione) | **+40.560 $** |
| Challenge FTMO | 92% passate, 2% fallite | Fase 1: **74% passate, 0% fallite, 26% non concluse**. Fase 1+2: **70%** |

Campione completo (2,7 anni): 329 trade, **+45.982 $**, profit factor 1,39, max DD 9,1%,
giornata peggiore −2,2%. Fase 1 FTMO: 81% passate, 0% fallite, 19% non concluse.

![equity](results/equity_H4.png)

## Le riserve

### 1. Il profitto viene dal lato long (cioè dal bull market dell'oro)
Su H4 i **long guadagnano +55.819 $**, mentre gli **short perdono −9.838 $**. Gli short perdono su
**tutti** i timeframe testati. Per anno (H4):

| Anno | Long | Short | Oro nell'anno |
|---|---|---|---|
| 2024 | +13.843 | −3.358 | +27% |
| 2025 | +24.423 | −13.863 | +65% |
| 2026 (fino ad agosto) | +10.360 | **+8.534** | +7% (con discesa da febbraio a luglio) |

Nel 2026, quando l'oro è sceso, gli short hanno guadagnato. Quindi la strategia è davvero un
trend-following nei due sensi. Funziona però solo quando c'è un trend forte.

### 2. Solo H4 regge. I timeframe bassi distruggono il conto

| TF | Trade | Profit factor | Netto | Max DD | FTMO fase 1 pass / fail |
|---|---|---|---|---|---|
| M15 | 5.612 | 0,99 | −29.308 $ | >100% | 36% / 63% |
| M30 | 2.828 | 1,01 | +6.473 $ | 86% | 41% / 56% |
| H1 | 1.358 | 1,01 | +4.531 $ | 68% | 50% / 42% |
| **H4** | **329** | **1,39** | **+45.982 $** | **9%** | **81% / 0%** |
| D1 | 65 | 1,91 | +19.141 $ | 5% | 35% / 0% (65% non concluse) |

### 3. Il "92%" richiede mesi di pazienza
Con circa 2,3 trade a settimana e un'attesa di +0,14R per trade, la fase 1 richiede in mediana
**circa 175 giorni**. Chi è partito a gennaio 2024 ha impiegato quasi **un anno**. FTMO oggi non ha
limiti di tempo, ma bisogna saperlo prima di comprare la challenge.

![ftmo](results/ftmo_rolling_H4.png)

### 4. Il target 3R conta poco
Su 329 trade solo **25 arrivano al target 3R** (7,6%) e 11 prendono lo stop pieno. Quasi tutti escono
sul trailing SAR:
- **181 piccole perdite**, in media −0,59R;
- **112 piccole vincite**, in media +0,79R.

È il trailing a fare la strategia, non il target da 3.000 $ mostrato nel video.

### 5. Senza il trend dell'oro il rischio esplode
Ho tolto dai dati la deriva media dell'oro (+35% l'anno), mantenendo identici volatilità e movimenti
intraday:

| H4, oro "piatto" | Profit factor | Netto | Max DD | FTMO fase 1 pass / fail |
|---|---|---|---|---|
| Long + short | 1,16 | +21.488 $ | **24%** | 69% / **13%** |
| Solo long | 1,18 | +12.178 $ | 13% | 56% / 3% |

Resta positiva, ma il drawdown triplica e le challenge iniziano a fallire.

## Cosa regge bene

- **Il timing del SAR vale qualcosa.** Ho confrontato la strategia con 300 simulazioni di entrate
  **casuali**, con le stesse uscite (stop fisso + 3R) e le stesse distanze di stop. La strategia batte
  il **99%** delle simulazioni casuali solo long e il **95%** di quelle long+short. Attenzione: anche
  le entrate casuali long guadagnano tutte in questo campione, perché l'oro è salito.
- **I parametri del SAR non sono "ottimizzati ad arte".** Su H4 tutte le 27 combinazioni testate sono
  in profitto:
  - accelerazione 0,01–0,03;
  - massimo 0,1–0,3;
  - target 2R, 3R oppure nessun target.

  Le versioni senza target però lasciano drawdown enormi sul flottante, quindi non sono adatte a FTMO.
- **I costi non la uccidono.** Con slippage di 0,5 $/oz e commissione di 0,035 $/oz per lato:
  - profit factor da 1,39 a **1,29**;
  - fallimenti FTMO dallo 0% al **3,6%**.

![random](results/random_control_H4.png)

## Conclusione operativa

1. Se la si usa, **solo su H4**, con rischio ≤ 1% per trade.
2. Bisogna aspettarsi **mesi** per passare la fase 1, non settimane.
3. Il rendimento passato poggia sul rally dell'oro 2024–2026. In un mercato laterale il drawdown può
   arrivare al 20–25% e una challenge su otto circa fallisce.
4. Prossimi esperimenti utili, non ancora fatti:
   - un **filtro di trend** (es. short solo sotto la EMA200 daily), da validare fuori campione per non sovra-ottimizzare;
   - i dati di un **mercato ribassista reale** (2013–2015).

## Ipotesi e limiti del test

- Entrata alla candela successiva al flip. Il video potrebbe entrare nell'istante della rottura,
  con stop leggermente diversi.
- Il cambio di giorno è sull'orario del server del broker (UTC), non su quello di Praga usato da FTMO.
- Il rischio è fisso a 1.000 $ per trade (come nel video), non ricalcolato sull'equity.
- È un solo strumento e un solo regime di mercato (rialzista). I risultati passati non garantiscono
  quelli futuri.

## Riprodurre

```bash
bash lab/data/fetch_data.sh                    # scarica i dati M5 (13 MB)
pip install pandas numpy matplotlib            # TA-Lib opzionale, solo per test_psar.py
python3 lab/strategies/gold_psar/run_lab.py    # circa 2 minuti, scrive results/
python3 lab/strategies/gold_psar/test_psar.py  # verifica il SAR contro TA-Lib
```

File in `results/`:
- `01_timeframes.csv`: confronto tra timeframe;
- `02_trades_H4.csv`: tutti i trade;
- `02_ftmo_rolling_H4.csv`: esito di ogni avvio della challenge;
- `03_by_year_H4.csv`: risultati per anno;
- `04_sar_sensitivity_H4.csv`: sensibilità ai parametri;
- `05_costs_H4.csv`: stress test sui costi;
- `07_detrended.csv`: test senza trend;
- `summary.json`: riepilogo.
