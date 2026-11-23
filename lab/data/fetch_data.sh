#!/usr/bin/env bash
# Scarica i dati storici XAUUSD M5 (broker Exness, prezzi bid, spread incluso)
# usati dal laboratorio. Fonte pubblica: github.com/Anilk2978/xauusd-csv
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f XAUUSDm_M5_202312010705_202608211705.csv ]; then
  rm -rf _src
  git clone --depth 1 https://github.com/Anilk2978/xauusd-csv.git _src
  mv _src/XAUUSDm_M5_202312010705_202608211705.csv .
  rm -rf _src
fi
ls -lh ./*.csv
