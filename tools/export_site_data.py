"""Export archived MATLAB/Octave CSV results to site/assets/plates-data.js.

Reads the committed CSV outputs under matlab/results/data/ and writes a compact
deterministic JS data bundle loaded by site/index.html for the four interactive
charts that replace the static plate images.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "matlab" / "results" / "data"
SITE_ASSETS = REPO_ROOT / "site" / "assets"
EXISTING_DATA_JS = SITE_ASSETS / "data.js"
OUTPUT_JS = SITE_ASSETS / "plates-data.js"


def _sig(val: float, digits: int = 6) -> float:
    if val == 0.0:
        return 0.0
    return float(f"{val:.{digits}g}")


def _r(val: float, decimals: int) -> float:
    return round(float(val), decimals)


def export_bode() -> dict:
    """Export all 1,000 points from bode_plot_data.csv plus summary markers."""
    arr = np.loadtxt(DATA_DIR / "bode_plot_data.csv", delimiter=",")
    f_hz = arr[:, 0]
    mag_abs = arr[:, 1]
    mag_db = arr[:, 2]
    phase_deg = arr[:, 3]

    summary: dict[tuple[str, str], float] = {}
    with (DATA_DIR / "frequency_response_summary.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            summary[(row["Parameter"].strip(), row["Units"].strip())] = float(row["Value"])

    idx_op = int(np.argmin(np.abs(f_hz - 1000.0)))
    idx_peak = int(np.argmax(mag_abs))
    peak_db = float(mag_db[idx_peak])
    db3 = peak_db - 20.0 * math.log10(math.sqrt(2.0))

    return {
        "source": "matlab/results/data/bode_plot_data.csv",
        "summarySource": "matlab/results/data/frequency_response_summary.csv",
        "count": int(len(f_hz)),
        "f": [_sig(v, 6) for v in f_hz],
        "db": [_r(v, 4) for v in mag_db],
        "deg": [_r(v, 4) for v in phase_deg],
        "markers": {
            "fnHz": _r(summary[("Natural Frequency (f_n)", "Hz")], 2),
            "opIdx": idx_op,
            "opF": _r(f_hz[idx_op], 2),
            "opDb": _r(mag_db[idx_op], 4),
            "opDeg": _r(phase_deg[idx_op], 4),
            "resIdx": idx_peak,
            "resF": _r(f_hz[idx_peak], 2),
            "resDb": _r(mag_db[idx_peak], 4),
            "resDeg": _r(phase_deg[idx_peak], 4),
            "db3": _r(db3, 4),
            "fLow3dB": _r(summary[("Lower -3dB Freq", "Hz")], 4),
            "fHigh3dB": _r(summary[("Upper -3dB Freq", "Hz")], 1),
        },
    }


def export_linearity() -> dict:
    """Export all 100 points from linearity_measurand_data.csv."""
    arr = np.loadtxt(DATA_DIR / "linearity_measurand_data.csv", delimiter=",")
    r_ohm, i_a, i_lin_a, e_lin_a, i_quad_a, e_quad_a = arr.T

    fso = float(i_a.max() - i_a.min())
    ss_tot = float(np.sum((i_a - i_a.mean()) ** 2))
    r2_lin = 1.0 - float(np.sum(e_lin_a**2)) / ss_tot
    r2_quad = 1.0 - float(np.sum(e_quad_a**2)) / ss_tot
    max_lin_err = float(np.max(np.abs(e_lin_a)))
    max_quad_err = float(np.max(np.abs(e_quad_a)))
    nl_lin_pct = (max_lin_err / fso) * 100.0
    nl_quad_pct = (max_quad_err / fso) * 100.0
    max_dev_idx = int(np.argmax(np.abs(e_lin_a)))

    # Baseline operating point (R = 10 kOhm, C_dl = 10 uF, L = 3 uH, f = 1 kHz, V = 1 V)
    # Matches matlab/sensitivity_analysis.m lines 21-28.
    s = 1j * 2.0 * math.pi * 1e3
    l_coil = 3e-6
    c_dl = 10e-6
    r_op = 10e3
    i_op_ua = abs((c_dl * s) / (l_coil * c_dl * s**2 + r_op * c_dl * s + 1.0)) * 1e6

    return {
        "source": "matlab/results/data/linearity_measurand_data.csv",
        "count": int(len(r_ohm)),
        "r": [_sig(v, 6) for v in r_ohm],
        "i": [_r(v * 1e6, 3) for v in i_a],
        "linFit": [_r(v * 1e6, 3) for v in i_lin_a],
        "linErr": [_r(v * 1e6, 3) for v in e_lin_a],
        "quadFit": [_r(v * 1e6, 3) for v in i_quad_a],
        "quadErr": [_r(v * 1e6, 3) for v in e_quad_a],
        "stats": {
            "r2Lin": _r(r2_lin, 6),
            "nlLinPct": _r(nl_lin_pct, 3),
            "maxLinErrUa": _r(max_lin_err * 1e6, 2),
            "maxDevIdx": max_dev_idx,
            "r2Quad": _r(r2_quad, 6),
            "nlQuadPct": _r(nl_quad_pct, 3),
            "maxQuadErrUa": _r(max_quad_err * 1e6, 2),
            "opR": r_op,
            "opIua": _r(i_op_ua, 4),
        },
    }


def export_dyn100() -> dict:
    """Export all 1,277 ODE samples from dynamic_response_data_v2.csv (0 to 100 ms)."""
    arr = np.loadtxt(DATA_DIR / "dynamic_response_data_v2.csv", delimiter=",")
    t_ms = arr[:, 0] * 1e3
    i_ma = arr[:, 1] * 1e3
    return {
        "source": "matlab/results/data/dynamic_response_data_v2.csv",
        "count": int(len(t_ms)),
        "t": [_r(v, 4) for v in t_ms],
        "i": [_r(v, 5) for v in i_ma],
        "stats": {
            "minMa": _r(float(i_ma.min()), 5),
            "maxMa": _r(float(i_ma.max()), 5),
            "endTms": _r(float(t_ms[-1]), 4),
            "endIma": _r(float(i_ma[-1]), 5),
        },
    }


def export_comp_current() -> dict:
    """Export 20 s current series from compensation_signals.csv.

    Uses every 20th of the 20,001 samples (1,001 points, matching window.EC_DATA.comp.t
    already loaded from site/assets/data.js) plus exact per-20-sample min/max bounds
    of I_meas_A so the full-run noise envelope is preserved without dropping peaks.
    """
    raw_js = EXISTING_DATA_JS.read_text(encoding="utf-8")
    existing = json.loads(raw_js.split("=", 1)[1].rstrip(";\n "))
    existing_t = existing["comp"]["t"]

    t_list: list[float] = []
    i_true_list: list[float] = []
    i_meas_list: list[float] = []
    i_comp_list: list[float] = []
    with (DATA_DIR / "compensation_signals.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            t_list.append(float(row["Time_s"]))
            i_true_list.append(float(row["I_true_A"]) * 1e3)
            i_meas_list.append(float(row["I_meas_A"]) * 1e3)
            i_comp_list.append(float(row["I_comp_A"]) * 1e3)

    step = 20
    n_full = len(t_list)
    sub_indices = list(range(0, n_full, step))
    sub_t = [round(t_list[k], 4) for k in sub_indices]
    if sub_t != existing_t:
        raise ValueError(
            "compensation_signals.csv[::20] timestamps do not match site/assets/data.js"
        )

    i_true = [_r(i_true_list[k], 5) for k in sub_indices]
    i_meas = [_r(i_meas_list[k], 5) for k in sub_indices]
    i_comp = [_r(i_comp_list[k], 5) for k in sub_indices]

    # Exact min/max envelope over each 20-sample window centered around sub_indices[j]
    # (covering all 20,001 samples with no gaps).
    meas_lo: list[float] = []
    meas_hi: list[float] = []
    half = step // 2
    for idx in sub_indices:
        lo_i = max(0, idx - half)
        hi_i = min(n_full, idx + half)
        if idx == n_full - 1:
            hi_i = n_full
        window = i_meas_list[lo_i:hi_i]
        meas_lo.append(_r(min(window), 5))
        meas_hi.append(_r(max(window), 5))

    return {
        "source": "matlab/results/data/compensation_signals.csv",
        "nFull": n_full,
        "step": step,
        "true": i_true,
        "meas": i_meas,
        "measLo": meas_lo,
        "measHi": meas_hi,
        "comp": i_comp,
        "stats": {
            "measMinMa": _r(min(i_meas_list), 5),
            "measMaxMa": _r(max(i_meas_list), 5),
            "compStartMa": _r(i_comp_list[0], 5),
            "compEndMa": _r(i_comp_list[-1], 5),
            "compMinMa": _r(min(i_comp_list), 5),
            "compMaxMa": _r(max(i_comp_list), 5),
        },
    }


def main() -> None:
    payload = {
        "bode": export_bode(),
        "lin": export_linearity(),
        "dyn100": export_dyn100(),
        "compI": export_comp_current(),
    }
    encoded = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    OUTPUT_JS.write_text(f"window.EC_PLATES={encoded};\n", encoding="utf-8")
    size_kb = OUTPUT_JS.stat().st_size / 1024.0
    print(f"Wrote {OUTPUT_JS.relative_to(REPO_ROOT)} ({size_kb:.1f} KiB)")


if __name__ == "__main__":
    main()
