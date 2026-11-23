"""Esegue tutti gli esperimenti sulla Gold Parabolic SAR Strategy e salva risultati + grafici.

    python3 lab/strategies/gold_psar/run_lab.py
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from backtest import Params, ftmo_rolling, ftmo_summary, load_m5, parabolic_sar, resample, run  # noqa: E402

OUT = Path(__file__).parent / "results"
OUT.mkdir(exist_ok=True)
COLS = ["label", "trades", "win_rate", "payoff", "profit_factor", "expectancy_r", "net_pnl",
        "max_dd_pct", "worst_day_pct", "long_pnl", "short_pnl", "sharpe_daily"]


def row(res, ftmo=True):
    s = {k: res.stats.get(k) for k in COLS}
    if ftmo:
        f = ftmo_summary(ftmo_rolling(res))
        s.update({"ftmo_p1_pass": f["p1_pass"], "ftmo_p1_fail": f["p1_fail"], "ftmo_p1_open": f["p1_open"],
                  "ftmo_p1_median_days": f["p1_median_days"], "ftmo_full_pass": f["full_pass"],
                  "ftmo_full_fail": f["full_fail"]})
    return s


def main():
    m5 = load_m5()
    base = Params(tf="H4")
    summary = {"data": {"first": str(m5.index[0]), "last": str(m5.index[-1]), "bars_m5": len(m5),
                        "gold_start": float(m5.open.iloc[0]), "gold_end": float(m5.close.iloc[-1])}}

    # 1) timeframe x direzione --------------------------------------------------------------
    rows = []
    for tf in ["M15", "M30", "H1", "H4", "D1"]:
        for long_only in (False, True):
            rows.append(row(run(m5, replace(base, tf=tf, long_only=long_only))))
    t1 = pd.DataFrame(rows)
    t1.to_csv(OUT / "01_timeframes.csv", index=False)
    print(t1.round(3).to_string())

    # 2) replica del video: H4, long+short, 3R, trailing SAR ---------------------------------
    main_res = run(m5, base)
    main_res.trades.to_csv(OUT / "02_trades_H4.csv", index=False)
    roll = ftmo_rolling(main_res)
    roll.to_csv(OUT / "02_ftmo_rolling_H4.csv", index=False)
    summary["H4_full"] = {**main_res.stats, **ftmo_summary(roll)}
    last2 = run(m5, replace(base, start=str((m5.index[-1] - pd.DateOffset(years=2)).date())))
    summary["H4_last2y"] = {**last2.stats, **ftmo_summary(ftmo_rolling(last2))}
    summary["H4_last2y_long_only"] = run(m5, replace(base, long_only=True,
                                                     start=str((m5.index[-1] - pd.DateOffset(years=2)).date()))).stats

    # 3) per anno (fuori campione "temporale") ----------------------------------------------
    tr = main_res.trades.copy()
    tr["year"] = tr.entry_time.dt.year
    tr["side"] = np.where(tr.dir > 0, "long", "short")
    by_year = tr.pivot_table(index="year", columns="side", values="pnl", aggfunc=["sum", "count"]).round(0)
    by_year.columns = [f"{a}_{b}" for a, b in by_year.columns]
    gold_y = m5.close.resample("YE").last()
    gold_y_open = m5.open.resample("YE").first()
    by_year["gold_change_pct"] = ((gold_y / gold_y_open - 1) * 100).round(1).values
    by_year.to_csv(OUT / "03_by_year_H4.csv")
    print(by_year)

    # 4) sensibilità parametri SAR su H4 ------------------------------------------------------
    rows = []
    for af in (0.01, 0.02, 0.03):
        for afmax in (0.1, 0.2, 0.3):
            for tgt in (2.0, 3.0, None):
                r = run(m5, replace(base, af0=af, step=af, af_max=afmax, target_r=tgt))
                rows.append(row(r, ftmo=False))
    t4 = pd.DataFrame(rows)
    t4.to_csv(OUT / "04_sar_sensitivity_H4.csv", index=False)

    # 5) costi ----------------------------------------------------------------------------
    rows = []
    for slip, comm in ((0, 0), (0.1, 0.0), (0.3, 0.0), (0.3, 0.035), (0.5, 0.035)):
        r = run(m5, replace(base, slippage=slip, commission_per_oz_side=comm))
        d = row(r, ftmo=True)
        d["label"] = f"slip {slip}$/oz comm {comm}$/oz/lato"
        rows.append(d)
    t5 = pd.DataFrame(rows)
    t5.to_csv(OUT / "05_costs_H4.csv", index=False)

    # 6) test di controllo: entrate CASUALI con le stesse uscite ----------------------------
    #    Confronto equo: stop fisso (niente trailing) e target 3R, così cambia solo il timing
    #    dell'entrata. Le distanze di stop sono pescate da quelle reali del SAR.
    tf4 = resample(m5, "H4")
    sar, trend = parabolic_sar(tf4.high.to_numpy(), tf4.low.to_numpy())
    flips = np.zeros(len(tf4), dtype=np.int8)
    flips[2:] = np.where(trend[1:-1] != trend[:-2], trend[1:-1], 0)
    dist = np.abs(tf4.open.to_numpy() - sar)[flips != 0]
    dist = dist[dist >= 0.5]
    rng = np.random.default_rng(42)
    control = {}
    for name, lo in (("long_only", True), ("long_short", False)):
        p = replace(base, trailing=False, long_only=lo)
        strat = run(m5, p, tf=tf4).stats
        n_sig = (flips > 0).sum() if lo else (flips != 0).sum()
        prob = n_sig / len(tf4)
        sims = []
        for _ in range(300):
            mask = rng.random(len(tf4)) < prob
            sig = np.where(mask, 1 if lo else rng.choice([-1, 1], len(tf4)), 0)
            sd = rng.choice(dist, len(tf4))
            r = run(m5, p, ext_signal=sig, ext_stop_dist=sd, tf=tf4)
            sims.append(r.stats.get("net_pnl", 0.0))
        sims = np.array(sims)
        control[name] = {"strategy_net_pnl": strat["net_pnl"], "strategy_pf": strat["profit_factor"],
                         "random_median": float(np.median(sims)), "random_p5": float(np.percentile(sims, 5)),
                         "random_p95": float(np.percentile(sims, 95)),
                         "pct_random_beaten": float((sims < strat["net_pnl"]).mean()),
                         "pct_random_profitable": float((sims > 0).mean())}
        np.save(OUT / f"06_random_{name}.npy", sims)  # usato dai grafici, non versionato
    summary["random_control"] = control

    # 7) oro "senza trend": si toglie la deriva media (+35%/anno) mantenendo volatilità e
    #    movimenti intraday. Simula un mercato laterale con la stessa microstruttura.
    t = (m5.index - m5.index[0]).total_seconds().to_numpy() / 86400
    mu = np.log(m5.close.iloc[-1] / m5.open.iloc[0]) / t[-1]
    flat = m5.copy()
    for c in ("open", "high", "low", "close"):
        flat[c] = m5[c] * np.exp(-mu * t)
    rows = []
    for tf in ("H1", "H4"):
        for long_only in (False, True):
            d = row(run(flat, replace(base, tf=tf, long_only=long_only)))
            d["label"] = "SENZA TREND " + d["label"]
            rows.append(d)
    t7 = pd.DataFrame(rows)
    t7.to_csv(OUT / "07_detrended.csv", index=False)
    summary["detrended_annual_drift_removed"] = float(np.exp(mu * 365) - 1)
    print(t7.round(3).to_string())
    print(json.dumps(control, indent=1))

    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    make_charts(m5, main_res, roll, control)


def make_charts(m5, main_res, roll, control):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as mdates

    plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
    tr = main_res.trades
    fig, ax = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for side, col, lab in ((0, "#2a6fdb", "Long + Short"), (1, "#1a9e5f", "Solo long"), (-1, "#d9534f", "Solo short")):
        t = tr if side == 0 else tr[tr.dir == side]
        ax[0].step(t.exit_time, 100_000 + t.pnl.cumsum(), where="post", color=col, label=lab, lw=1.4)
    ax[0].axhline(110_000, color="#888", ls="--", lw=0.8)
    ax[0].text(tr.exit_time.iloc[0], 110_600, "target FTMO fase 1 (+10%)", color="#666", fontsize=8)
    ax[0].axhline(90_000, color="#c33", ls=":", lw=0.8)
    ax[0].set_ylabel("Equity (\\$), rischio 1.000 \\$/trade")
    ax[0].set_title("Gold Parabolic SAR, H4, 3R + trailing SAR, dati XAUUSD reali (M5)")
    ax[0].legend(loc="upper left", frameon=False)
    d1 = m5.close.resample("1D").last().dropna()
    ax[1].plot(d1.index, d1.values, color="#b8860b", lw=1)
    ax[1].set_ylabel("Oro (\\$/oz)")
    ax[1].xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    fig.tight_layout()
    fig.savefig(OUT / "equity_H4.png")
    plt.close(fig)

    # esiti FTMO per data di partenza
    fig, ax = plt.subplots(figsize=(10, 2.6))
    colors = {"pass": "#1a9e5f", "fail": "#d9534f", "open": "#bbbbbb"}
    for k, c in colors.items():
        r = roll[roll.phase1 == k]
        ax.scatter(r.start_day, r.phase1_days.fillna(0), s=6, color=c, label=f"fase 1 {k}")
    ax.set_ylabel("giorni per passare")
    ax.set_title("Challenge FTMO fase 1 (+10%) avviata ogni giorno: esito e durata")
    ax.legend(frameon=False, ncol=3, loc="upper right")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
    fig.tight_layout()
    fig.savefig(OUT / "ftmo_rolling_H4.png")
    plt.close(fig)

    # controllo casuale
    fig, axs = plt.subplots(1, 2, figsize=(10, 3))
    for a, name, title in ((axs[0], "long_only", "Solo long"), (axs[1], "long_short", "Long + short")):
        sims = np.load(OUT / f"06_random_{name}.npy")
        a.hist(sims / 1000, bins=30, color="#9bb7e0")
        a.axvline(control[name]["strategy_net_pnl"] / 1000, color="#d9534f", lw=2, label="strategia SAR")
        a.set_title(f"{title}: entrate casuali (300 sim.) vs SAR")
        a.set_xlabel("P&L netto (k$)")
        a.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "random_control_H4.png")
    plt.close(fig)


if __name__ == "__main__":
    main()
