"""Sync committed MATLAB/Octave CSVs into paper/data/ for self-contained LaTeX CI.

The Paper workflow (.github/workflows/paper.yml) mounts only paper/ into the
TeX Live container, so pgfplots figures read committed CSVs under paper/data/.
For the 20,001-row compensation trace, this script exports a compact,
step-preserving, min/max-envelope CSV so pdflatex stays well within TeX memory
while preserving exact extrema and step transitions.
"""

from __future__ import annotations

import csv
import math
import shutil
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DATA = REPO_ROOT / "matlab" / "results" / "data"
PAPER_DATA = REPO_ROOT / "paper" / "data"

EXACT_COPIES = (
    "static_response_data.csv",
    "linearity_measurand_data.csv",
    "bode_plot_data.csv",
    "dynamic_response_data_v2.csv",
    "static_response_data_v2.csv",
)


def _export_compensation_plot_csv() -> Path:
    t_list: list[float] = []
    err_raw_list: list[float] = []
    err_comp_list: list[float] = []
    i_true_list: list[float] = []
    i_meas_list: list[float] = []
    i_comp_list: list[float] = []

    with (SRC_DATA / "compensation_signals.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            t_list.append(float(row["Time_s"]))
            err_raw_list.append(float(row["Error_raw"]) * 1e6)  # uS/cm
            err_comp_list.append(float(row["Error_comp"]) * 1e6)  # uS/cm
            i_true_list.append(float(row["I_true_A"]) * 1e3)  # mA
            i_meas_list.append(float(row["I_meas_A"]) * 1e3)  # mA
            i_comp_list.append(float(row["I_comp_A"]) * 1e3)  # mA

    n = len(t_list)
    assert n == 20001
    t = np.asarray(t_list, dtype=float)
    err_raw = np.asarray(err_raw_list, dtype=float)
    err_comp = np.asarray(err_comp_list, dtype=float)
    i_true = np.asarray(i_true_list, dtype=float)
    i_meas = np.asarray(i_meas_list, dtype=float)
    i_comp = np.asarray(i_comp_list, dtype=float)

    step = 20
    half = step // 2
    idx_set = set(range(0, n, step))
    for boundary in (4000, 8000, 12000, 16000):
        idx_set.add(boundary - 1)
        idx_set.add(boundary)
    idx_set.add(n - 1)
    indices = sorted(idx_set)

    out_path = PAPER_DATA / "compensation_plot_data.csv"
    rows_out: list[dict[str, str]] = []
    min_raw, max_raw = float("inf"), float("-inf")
    min_meas, max_meas = float("inf"), float("-inf")
    min_ecomp, max_ecomp = float("inf"), float("-inf")

    for idx in indices:
        # Keep window within the same 4 s plateau so step jumps never smear the noise band.
        plateau = min(idx // 4000, 4)
        p_start = plateau * 4000
        p_end = n if plateau == 4 else (plateau + 1) * 4000
        lo_i = max(p_start, idx - half)
        hi_i = min(p_end, idx + half)
        if lo_i >= hi_i:
            lo_i, hi_i = idx, idx + 1

        er_lo = float(err_raw[lo_i:hi_i].min())
        er_hi = float(err_raw[lo_i:hi_i].max())
        im_lo = float(i_meas[lo_i:hi_i].min())
        im_hi = float(i_meas[lo_i:hi_i].max())

        min_raw = min(min_raw, er_lo)
        max_raw = max(max_raw, er_hi)
        min_meas = min(min_meas, im_lo)
        max_meas = max(max_meas, im_hi)
        min_ecomp = min(min_ecomp, float(err_comp[idx]))
        max_ecomp = max(max_ecomp, float(err_comp[idx]))

        rows_out.append(
            {
                "t_s": f"{t[idx]:.4f}",
                "err_raw_lo_us": f"{er_lo:.5f}",
                "err_raw_hi_us": f"{er_hi:.5f}",
                "err_comp_us": f"{err_comp[idx]:.5f}",
                "i_true_ma": f"{i_true[idx]:.5f}",
                "i_meas_lo_ma": f"{im_lo:.5f}",
                "i_meas_hi_ma": f"{im_hi:.5f}",
                "i_comp_ma": f"{i_comp[idx]:.5f}",
            }
        )

    assert math.isclose(min_raw, float(err_raw.min()), abs_tol=1e-4)
    assert math.isclose(max_raw, float(err_raw.max()), abs_tol=1e-4)
    assert math.isclose(min_meas, float(i_meas.min()), abs_tol=1e-4)
    assert math.isclose(max_meas, float(i_meas.max()), abs_tol=1e-4)
    assert math.isclose(min_ecomp, float(err_comp.min()), abs_tol=1e-4)
    assert math.isclose(max_ecomp, float(err_comp.max()), abs_tol=1e-4)

    fieldnames = list(rows_out[0].keys())
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows_out)
    return out_path


def main() -> None:
    PAPER_DATA.mkdir(parents=True, exist_ok=True)
    for name in EXACT_COPIES:
        dst = PAPER_DATA / name
        shutil.copyfile(SRC_DATA / name, dst)
        print(f"Copied {dst.relative_to(REPO_ROOT)}")
    comp_out = _export_compensation_plot_csv()
    print(f"Wrote {comp_out.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
