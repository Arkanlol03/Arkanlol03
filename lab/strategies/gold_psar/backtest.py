"""
Gold Parabolic SAR Strategy - motore di backtest.

Regole (dal video "Gold Parabolic SAR Strategy"):
  1. Quando il prezzo rompe SOPRA i puntini del SAR -> apre BUY
     (simmetrico: rompe SOTTO -> SELL, disattivabile con long_only).
  2. I puntini sono lo STOP (stop iniziale = valore SAR al momento dell'entrata).
     Su un conto da 100K ogni trade rischia 1.000 $ (1%), il target vale ~3.000 $ (3R).
  3. Quando il prezzo rompe i puntini nel verso opposto, il trade si chiude
     (lo stop segue il SAR -> trailing stop, "small win").

Metodo:
  * Il SAR e i segnali sono calcolati sulle candele del timeframe scelto (M15/M30/H1/H4).
  * L'entrata avviene all'APERTURA della candela successiva al flip (nessun look-ahead).
  * La gestione di stop/target avviene sulle candele M5 sottostanti, quindi se stop e
    target vengono toccati nella stessa candela del timeframe si sa quale arriva prima.
    Se entrambi cadono nella stessa candela M5 si assume lo STOP (ipotesi prudente).
  * Costi: spread reale del broker (colonna SPREAD) + commissione + slippage opzionale.
  * Rischio fisso in dollari (1% del capitale iniziale), come nel video.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path

import numpy as np
import pandas as pd

DATA_FILE = Path(__file__).resolve().parents[2] / "data" / "XAUUSDm_M5_202312010705_202608211705.csv"
POINT = 0.001  # XAUUSDm: 3 decimali -> 1 punto = 0.001 $


# --------------------------------------------------------------------------- dati
def load_m5(path: Path = DATA_FILE) -> pd.DataFrame:
    df = pd.read_csv(path, sep="\t")
    df.columns = [c.strip("<>").lower() for c in df.columns]
    df.index = pd.to_datetime(df["date"] + " " + df["time"], format="%Y.%m.%d %H:%M:%S")
    df = df[["open", "high", "low", "close", "tickvol", "spread"]].astype(float)
    df["spread"] = df["spread"] * POINT  # in dollari per oncia
    return df[~df.index.duplicated()].sort_index()


TF_RULE = {"M15": "15min", "M30": "30min", "H1": "1h", "H4": "4h", "D1": "1D"}


def resample(m5: pd.DataFrame, tf: str) -> pd.DataFrame:
    if tf == "M5":
        return m5.copy()
    agg = {"open": "first", "high": "max", "low": "min", "close": "last", "tickvol": "sum", "spread": "mean"}
    out = m5.resample(TF_RULE[tf], label="left", closed="left").agg(agg)
    return out.dropna(subset=["open"])


# --------------------------------------------------------------------------- indicatore
def parabolic_sar(high: np.ndarray, low: np.ndarray, af0=0.02, step=0.02, af_max=0.2):
    """Parabolic SAR di Wilder, stessa logica di TA-Lib (= TradingView / MT5).

    sar[t]   = livello dei 'puntini' IN VIGORE durante la candela t (noto prima che t inizi):
               è lo stop che un trade aperto durante t deve usare.
    trend[t] = +1 / -1 dopo aver processato la candela t (cambia se la candela t tocca il SAR).
    Nota: sulla candela di inversione TA-Lib disegna già il nuovo SAR; qui invece sar[t]
    resta il livello che è stato bucato, perché è quello che conta per la gestione del trade.
    """
    n = len(high)
    sar = np.full(n, np.nan)
    trend = np.zeros(n, dtype=np.int8)
    if n < 2:
        return sar, trend
    plus_dm = high[1] - high[0]
    minus_dm = low[0] - low[1]
    up = not (minus_dm > 0 and minus_dm > plus_dm)
    if up:
        ep, s = high[1], low[0]
    else:
        ep, s = low[1], high[0]
    af = af0
    trend[0] = 1 if up else -1
    for t in range(1, n):
        p_lo, p_hi, lo, hi = low[t - 1], high[t - 1], low[t], high[t]
        sar[t] = s
        if up:
            if lo <= s:                      # inversione al ribasso
                up = False
                s = max(ep, p_hi, hi)
                ep, af = lo, af0
                s = max(s + af * (ep - s), p_hi, hi)
            else:
                if hi > ep:
                    ep, af = hi, min(af + step, af_max)
                s = min(s + af * (ep - s), p_lo, lo)
        else:
            if hi >= s:                      # inversione al rialzo
                up = True
                s = min(ep, p_lo, lo)
                ep, af = hi, af0
                s = min(s + af * (ep - s), p_lo, lo)
            else:
                if lo < ep:
                    ep, af = lo, min(af + step, af_max)
                s = max(s + af * (ep - s), p_hi, hi)
        trend[t] = 1 if up else -1
    return sar, trend


# --------------------------------------------------------------------------- simulazione
@dataclass
class Params:
    tf: str = "H1"
    af0: float = 0.02
    step: float = 0.02
    af_max: float = 0.2
    target_r: float | None = 3.0   # None = nessun target, solo trailing SAR
    trailing: bool = True          # regola 3: chiude quando il prezzo rompe i puntini
    long_only: bool = False
    initial_capital: float = 100_000.0
    risk_usd: float = 1_000.0      # 1% del capitale iniziale
    commission_per_oz_side: float = 0.0  # $ per oncia per lato (100 oz = 1 lotto)
    slippage: float = 0.0          # $ per oncia su entrata e uscita
    max_leverage: float = 30.0     # FTMO metalli ~1:30 (limita size con stop strettissimi)
    min_stop: float = 0.5          # $: scarta segnali con stop ridicolmente vicino
    start: str | None = None
    end: str | None = None

    def label(self) -> str:
        tgt = f"{self.target_r:g}R" if self.target_r else "noTP"
        d = "long" if self.long_only else "L+S"
        sar = f"SAR{self.af0:g}/{self.af_max:g}"
        return f"{self.tf} {d} {tgt} {sar}{'' if self.trailing else ' fixedSL'}"


@dataclass
class Result:
    params: Params
    trades: pd.DataFrame
    m5_index: pd.DatetimeIndex
    closed_cum: np.ndarray      # P&L realizzato cumulato a fine di ogni candela M5
    open_worst: np.ndarray      # P&L flottante nel punto peggiore di ogni candela M5
    open_close: np.ndarray      # P&L flottante alla chiusura di ogni candela M5
    stats: dict = field(default_factory=dict)


def run(m5: pd.DataFrame, p: Params, ext_signal: np.ndarray | None = None,
        ext_stop_dist: np.ndarray | None = None, tf: pd.DataFrame | None = None) -> Result:
    """Esegue il backtest. ext_signal/ext_stop_dist servono per i test di controllo
    (entrate casuali): direzione e distanza dello stop per ogni candela del timeframe."""
    if p.start or p.end:
        m5 = m5.loc[p.start:p.end]
    if tf is None:
        tf = resample(m5, p.tf)
    sar, trend = parabolic_sar(tf["high"].to_numpy(), tf["low"].to_numpy(), p.af0, p.step, p.af_max)

    # segnale sulla candela k = il trend si è invertito sulla candela k-1
    sig = np.zeros(len(tf), dtype=np.int8)
    sig[2:] = np.where(trend[1:-1] != trend[:-2], trend[1:-1], 0)
    if ext_signal is not None:
        sig = ext_signal.astype(np.int8)

    # mappa ogni M5 alla sua candela del timeframe
    tf_pos = tf.index.searchsorted(m5.index, side="right") - 1
    first_of_bar = np.r_[True, tf_pos[1:] != tf_pos[:-1]]

    o, h, l, c = (m5[x].to_numpy() for x in ("open", "high", "low", "close"))
    spr = m5["spread"].to_numpy()
    n = len(m5)
    closed_cum = np.zeros(n)
    open_worst = np.zeros(n)
    open_close = np.zeros(n)

    trades = []
    realized = 0.0
    pos = 0
    entry = stop0 = target = size = cost = 0.0
    entry_i = 0
    for i in range(n):
        k = tf_pos[i]
        # ---- entrata all'apertura della candela del timeframe successiva al flip
        if pos == 0 and first_of_bar[i] and k >= 0 and sig[k] != 0:
            d = int(sig[k])
            if not (p.long_only and d < 0):
                px = o[i] + d * p.slippage
                st = sar[k] if ext_stop_dist is None else px - d * ext_stop_dist[k]
                risk = (px - st) * d
                if risk >= p.min_stop:
                    size = min(p.risk_usd / risk, p.max_leverage * p.initial_capital / px)
                    pos, entry, stop0, entry_i = d, px, st, i
                    target = px + d * p.target_r * risk if p.target_r else np.nan
                    cost = size * (spr[i] + 2 * p.commission_per_oz_side)
        # ---- gestione posizione su M5
        if pos != 0:
            sl = stop0
            if p.trailing and not np.isnan(sar[k]):
                sl = max(stop0, sar[k]) if pos > 0 else min(stop0, sar[k])
            exit_px = None
            reason = ""
            if pos > 0:
                if o[i] <= sl:
                    exit_px, reason = o[i], "stop"
                elif l[i] <= sl:
                    exit_px, reason = sl, "stop"
                elif p.target_r and o[i] >= target:
                    exit_px, reason = o[i], "target"
                elif p.target_r and h[i] >= target:
                    exit_px, reason = target, "target"
            else:
                # lo short si chiude sull'ASK: il prezzo bid + spread tocca il livello
                if o[i] + spr[i] >= sl:
                    exit_px, reason = o[i] + spr[i], "stop"
                elif h[i] + spr[i] >= sl:
                    exit_px, reason = sl, "stop"
                elif p.target_r and o[i] + spr[i] <= target:
                    exit_px, reason = o[i] + spr[i], "target"
                elif p.target_r and l[i] + spr[i] <= target:
                    exit_px, reason = target, "target"
            if exit_px is not None:
                exit_px -= pos * p.slippage
                if reason == "stop" and (exit_px - stop0) * pos > 0:
                    reason = "trail_win" if (exit_px - entry) * pos > 0 else "trail_loss"
                gross = (exit_px - entry) * pos * size
                # lo spread dello short è già nel prezzo di uscita (ask)
                net = gross - (cost if pos > 0 else size * 2 * p.commission_per_oz_side)
                realized += net
                trades.append({
                    "entry_time": m5.index[entry_i], "exit_time": m5.index[i], "dir": pos,
                    "entry": entry, "stop": stop0, "target": target, "exit": exit_px,
                    "size_oz": size, "pnl": net, "r": net / p.risk_usd, "reason": reason,
                    "bars_m5": i - entry_i + 1,
                })
                pos = 0
            else:
                worst = l[i] if pos > 0 else h[i] + spr[i]
                fee = cost if pos > 0 else size * 2 * p.commission_per_oz_side
                open_worst[i] = (worst - entry) * pos * size - fee
                open_close[i] = ((c[i] if pos > 0 else c[i] + spr[i]) - entry) * pos * size - fee
        closed_cum[i] = realized

    tr = pd.DataFrame(trades)
    res = Result(p, tr, m5.index, closed_cum, open_worst, open_close)
    res.stats = compute_stats(res)
    return res


# --------------------------------------------------------------------------- statistiche
def compute_stats(res: Result) -> dict:
    p, tr = res.params, res.trades
    cap = p.initial_capital
    eq_low = cap + res.closed_cum + np.minimum(res.open_worst, 0)
    eq_close = cap + res.closed_cum + res.open_close
    peak = np.maximum.accumulate(eq_close)
    dd = (eq_low - peak) / cap
    codes, _ = pd.factorize(res.m5_index.normalize())
    first = np.r_[0, np.flatnonzero(np.diff(codes)) + 1]
    day_start = np.r_[0.0, res.closed_cum][first]          # saldo chiuso a inizio giornata
    day_low = np.minimum.reduceat(eq_low - cap, first)
    worst_day = ((day_low - day_start) / cap).min()
    day_close = (eq_close - cap)[np.r_[first[1:] - 1, len(codes) - 1]]
    daily_pnl = pd.Series(np.diff(np.r_[0.0, day_close]))
    if tr.empty:
        return {"label": p.label(), "trades": 0}
    wins, losses = tr[tr.pnl > 0], tr[tr.pnl <= 0]
    years = (res.m5_index[-1] - res.m5_index[0]).days / 365.25
    s = {
        "label": p.label(),
        "trades": len(tr),
        "trades_per_week": len(tr) / (years * 52),
        "win_rate": len(wins) / len(tr),
        "avg_win": wins.pnl.mean() if len(wins) else 0.0,
        "avg_loss": losses.pnl.mean() if len(losses) else 0.0,
        "payoff": (wins.pnl.mean() / -losses.pnl.mean()) if len(wins) and len(losses) else np.nan,
        "profit_factor": wins.pnl.sum() / -losses.pnl.sum() if len(losses) else np.inf,
        "expectancy_r": tr.r.mean(),
        "net_pnl": tr.pnl.sum(),
        "return_pct": tr.pnl.sum() / cap,
        "max_dd_pct": dd.min(),
        "worst_day_pct": worst_day,
        "sharpe_daily": daily_pnl.mean() / daily_pnl.std() * np.sqrt(252) if daily_pnl.std() > 0 else np.nan,
        "long_pnl": tr[tr.dir > 0].pnl.sum(),
        "short_pnl": tr[tr.dir < 0].pnl.sum(),
        "n_target": int((tr.reason == "target").sum()),
        "n_stop": int((tr.reason == "stop").sum()),
        "n_trail_win": int((tr.reason == "trail_win").sum()),
        "n_trail_loss": int((tr.reason == "trail_loss").sum()),
        "max_consec_losses": _max_streak(tr.pnl.values <= 0),
        "years": years,
    }
    return s


def _max_streak(mask) -> int:
    best = cur = 0
    for m in mask:
        cur = cur + 1 if m else 0
        best = max(best, cur)
    return best


# --------------------------------------------------------------------------- FTMO
@dataclass
class FtmoRules:
    target1: float = 0.10       # Fase 1 (Challenge)
    target2: float = 0.05       # Fase 2 (Verification)
    max_daily_loss: float = 0.05
    max_loss: float = 0.10
    min_trading_days: int = 4


def ftmo_rolling(res: Result, rules: FtmoRules = FtmoRules()) -> pd.DataFrame:
    """Avvia una challenge FTMO da 100K ogni giorno di trading del campione.

    Per ogni avvio: la challenge parte col primo trade aperto da quel giorno in poi.
    Esito: 'pass' (target raggiunto sul saldo chiuso, rispettando i limiti),
           'fail' (violato daily loss o max loss), 'open' (dati finiti prima dell'esito).
    Il rischio per trade è fisso in $, quindi il percorso del P&L è lo stesso per tutti gli
    avvii: cambia solo il punto di partenza.
    """
    cap = res.params.initial_capital
    tr = res.trades
    if tr.empty:
        return pd.DataFrame()
    idx = res.m5_index
    closed = res.closed_cum
    eq_low_off = closed + np.minimum(res.open_worst, 0)
    day = idx.normalize()
    day_codes, day_uni = pd.factorize(day)
    first_of_day = np.r_[0, np.flatnonzero(np.diff(day_codes)) + 1]
    start_closed_of_day = np.r_[0.0, closed][first_of_day]  # realizzato prima del giorno
    day_start_bal = start_closed_of_day[day_codes]
    daily_breach = eq_low_off < day_start_bal - rules.max_daily_loss * cap
    trade_entry_pos = idx.get_indexer(tr.entry_time)
    trade_exit_pos = idx.get_indexer(tr.exit_time)
    trade_days = day_codes[trade_entry_pos]

    def phase(start_trade: int, tgt: float):
        if start_trade >= len(tr):
            return "open", None, None
        a = trade_entry_pos[start_trade]
        base = closed[a - 1] if a > 0 else 0.0
        seg_low = eq_low_off[a:] - base
        seg_closed = closed[a:] - base
        hit_t = np.flatnonzero(seg_closed >= tgt * cap)
        hit_l = np.flatnonzero((seg_low < -rules.max_loss * cap) | daily_breach[a:])
        it = hit_t[0] if len(hit_t) else np.inf
        il = hit_l[0] if len(hit_l) else np.inf
        if il <= it and il != np.inf:
            return "fail", a + int(il), None
        if it == np.inf:
            return "open", None, None
        end = a + int(it)
        # giorni di trading minimi: se non raggiunti, si continua a "tradare" finché lo sono
        tdays = len(np.unique(trade_days[(trade_entry_pos >= a) & (trade_entry_pos <= end)]))
        if tdays < rules.min_trading_days:
            # approssimazione: si aspetta il trade che porta ai giorni minimi
            later = np.flatnonzero(trade_entry_pos > end)
            need = rules.min_trading_days - tdays
            if len(later) < need:
                return "open", None, None
            j = later[need - 1]
            end2 = trade_exit_pos[j]
            if np.any(hit_l < end2 - a + 1) if len(hit_l) else False:
                return "fail", a + int(hit_l[hit_l < end2 - a + 1][0]), None
            end = end2
        nxt = np.searchsorted(trade_entry_pos, end, side="right")
        return "pass", end, nxt

    rows = []
    for d in range(len(day_uni)):
        first_trade = np.searchsorted(trade_days, d, side="left")
        if first_trade >= len(tr):
            break
        r1, end1, nxt = phase(first_trade, rules.target1)
        row = {"start_day": day_uni[d], "phase1": r1,
               "phase1_days": (idx[end1] - day_uni[d]).days if end1 is not None else np.nan}
        if r1 == "pass":
            r2, end2, _ = phase(nxt, rules.target2)
            row["phase2"] = r2
            row["phase2_days"] = (idx[end2] - idx[end1]).days if (end2 is not None and r2 == "pass") else np.nan
        else:
            row["phase2"] = "-"
            row["phase2_days"] = np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def ftmo_summary(roll: pd.DataFrame) -> dict:
    if roll.empty:
        return {}
    n = len(roll)
    p1 = roll.phase1.value_counts()
    both_pass = ((roll.phase1 == "pass") & (roll.phase2 == "pass")).sum()
    both_fail = ((roll.phase1 == "fail") | (roll.phase2 == "fail")).sum()
    decided1 = p1.get("pass", 0) + p1.get("fail", 0)
    return {
        "starts": n,
        "p1_pass": p1.get("pass", 0) / n,
        "p1_fail": p1.get("fail", 0) / n,
        "p1_open": p1.get("open", 0) / n,
        "p1_pass_of_decided": p1.get("pass", 0) / decided1 if decided1 else np.nan,
        "p1_median_days": roll.loc[roll.phase1 == "pass", "phase1_days"].median(),
        "full_pass": both_pass / n,
        "full_fail": both_fail / n,
        "full_open": 1 - (both_pass + both_fail) / n,
    }
