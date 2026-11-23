"""Verifica che il Parabolic SAR del laboratorio coincida con TA-Lib (= TradingView/MT5).

    python3 lab/strategies/gold_psar/test_psar.py      (richiede: pip install TA-Lib)
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from backtest import load_m5, parabolic_sar, resample  # noqa: E402

try:
    import talib
except ImportError:
    sys.exit("TA-Lib non installato: pip install TA-Lib")

m5 = load_m5()
for tf in ("M15", "H1", "H4"):
    bars = resample(m5, tf)
    h, l = bars.high.to_numpy(), bars.low.to_numpy()
    sar, trend = parabolic_sar(h, l)
    ref = talib.SAR(h, l, 0.02, 0.2)
    flip = np.r_[False, trend[1:] != trend[:-1]]
    ok = ~flip
    ok[:3] = False  # inizializzazione
    assert np.allclose(sar[ok], ref[ok]), tf
    assert (np.where(ref <= l, 1, -1)[3:] == trend[3:]).all(), tf
    print(f"{tf}: SAR identico a TA-Lib su {ok.sum()} candele, inversioni identiche")
