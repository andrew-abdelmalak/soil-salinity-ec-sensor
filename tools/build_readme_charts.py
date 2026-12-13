"""Generate light and dark README SVG charts from committed MATLAB/Octave CSV outputs.

Deterministic single-command builder:
    python3 tools/build_readme_charts.py

Asserts all published key metrics before writing any SVG under docs/figures/.
Reuses the linearity layout from the pilot chart and validates against the site
data bundles (tools/export_site_data.py and site/assets/data.js).
"""

from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.export_site_data import export_comp_current, export_linearity  # noqa: E402

DATA_DIR = REPO_ROOT / "matlab" / "results" / "data"
SITE_DATA_JS = REPO_ROOT / "site" / "assets" / "data.js"
OUT_DIR = REPO_ROOT / "docs" / "figures"

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#ffffff",
        "fg": "#1f2328",
        "muted": "#59636e",
        "grid": "#d0d7de",
        "a": "#0969da",
        "b": "#cf222e",
        "c": "#1a7f37",
    },
    "dark": {
        "bg": "#0d1117",
        "fg": "#e6edf3",
        "muted": "#8b949e",
        "grid": "#30363d",
        "a": "#58a6ff",
        "b": "#ff7b72",
        "c": "#3fb950",
    },
}

SVG_METADATA = {"Creator": "tools/build_readme_charts.py", "Date": None}


def _load_site_core() -> dict:
    raw = SITE_DATA_JS.read_text(encoding="utf-8")
    return json.loads(raw.split("=", 1)[1].rstrip(";\n "))


def _apply_theme(theme: dict[str, str], font_size: float) -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": font_size,
            "mathtext.fontset": "dejavusans",
            "text.color": theme["fg"],
            "axes.labelcolor": theme["fg"],
            "xtick.color": theme["fg"],
            "ytick.color": theme["fg"],
            "axes.edgecolor": theme["grid"],
            "svg.hashsalt": "soil-salinity-ec-sensor",
        }
    )


def _save_svg(fig: plt.Figure, stem: str, theme_name: str, bg: str) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{stem}-{theme_name}.svg"
    fig.savefig(path, format="svg", facecolor=bg, metadata=SVG_METADATA)
    return path


def _load_and_verify_all() -> dict:
    """Load all datasets and assert every published key metric before saving."""
    site_core = _load_site_core()

    # 1. Baseline linearity (pilot specification + site export cross-check)
    lin_csv = np.loadtxt(DATA_DIR / "linearity_measurand_data.csv", delimiter=",")
    r_lin, i_lin_actual, i_lin_fit, e_lin, i_quad_fit, e_quad = lin_csv.T
    fso = float(i_lin_actual.max() - i_lin_actual.min())
    nl_lin = 100.0 * float(np.abs(e_lin).max()) / fso
    nl_quad = 100.0 * float(np.abs(e_quad).max()) / fso
    assert len(r_lin) == 100
    assert math.isclose(fso * 1e6, 60003.044, abs_tol=0.05)
    assert abs(nl_lin - 76.838) < 0.05, f"Linear NL mismatch: {nl_lin:.3f}%"
    assert abs(nl_quad - 73.855) < 0.05, f"Quadratic NL mismatch: {nl_quad:.3f}%"

    site_lin = export_linearity()
    assert abs(site_lin["stats"]["nlLinPct"] - nl_lin) < 1e-2
    assert abs(site_lin["stats"]["nlQuadPct"] - nl_quad) < 1e-2

    # 2. Optimized static response (K_cell = 0.1, C_dl = 20 uF)
    stat2 = np.loadtxt(DATA_DIR / "static_response_data_v2.csv", delimiter=",")
    r_stat2, i_stat2 = stat2[:, 0], stat2[:, 1]
    assert len(r_stat2) == 100
    assert math.isclose(r_stat2[0], 5.0, rel_tol=1e-9)
    assert math.isclose(r_stat2[-1], 200e3, rel_tol=1e-9)
    assert math.isclose(i_stat2[0], 0.106584556, rel_tol=1e-5)
    assert math.isclose(i_stat2[-1], 5.0e-6, rel_tol=1e-5)

    site_stat2 = np.asarray(site_core["static2"], dtype=float)
    assert np.allclose(site_stat2[:, 0], r_stat2, rtol=1e-6)
    assert np.allclose(site_stat2[:, 1], i_stat2, rtol=1e-5)

    # Analytical fresh-water operating point at R_soil = 15 kOhm (K_cell = 0.1)
    s_op = 1j * 2.0 * math.pi * 1e3
    i_fresh_opt = abs((20e-6 * s_op) / (3e-6 * 20e-6 * s_op**2 + 15e3 * 20e-6 * s_op + 1.0))
    assert math.isclose(i_fresh_opt * 1e6, 66.6667, abs_tol=0.05)

    # 3 & 4. Noise and drift compensation (20,001 samples at 1 kHz)
    t_list: list[float] = []
    ec_true_list: list[float] = []
    err_raw_list: list[float] = []
    err_comp_list: list[float] = []
    i_true_list: list[float] = []
    i_meas_list: list[float] = []
    i_comp_list: list[float] = []
    with (DATA_DIR / "compensation_signals.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            t_list.append(float(row["Time_s"]))
            ec_true_list.append(float(row["EC_true"]))
            err_raw_list.append(float(row["Error_raw"]))
            err_comp_list.append(float(row["Error_comp"]))
            i_true_list.append(float(row["I_true_A"]) * 1e3)
            i_meas_list.append(float(row["I_meas_A"]) * 1e3)
            i_comp_list.append(float(row["I_comp_A"]) * 1e3)

    t_comp = np.asarray(t_list, dtype=float)
    ec_true = np.asarray(ec_true_list, dtype=float)
    err_raw = np.asarray(err_raw_list, dtype=float)
    err_comp = np.asarray(err_comp_list, dtype=float)
    i_true = np.asarray(i_true_list, dtype=float)
    i_meas = np.asarray(i_meas_list, dtype=float)
    i_comp = np.asarray(i_comp_list, dtype=float)

    assert len(t_comp) == 20001
    mean_ec = float(np.mean(ec_true))
    rmse_raw = float(np.sqrt(np.mean(err_raw**2)))
    rmse_comp = float(np.sqrt(np.mean(err_comp**2)))
    rmse_raw_pct = 100.0 * rmse_raw / mean_ec
    rmse_comp_pct = 100.0 * rmse_comp / mean_ec
    max_err_raw = float(np.max(np.abs(err_raw)))
    max_err_comp = float(np.max(np.abs(err_comp)))

    assert math.isclose(rmse_raw, 3.118213e-7, rel_tol=1e-4)
    assert math.isclose(rmse_comp, 1.253469e-6, rel_tol=1e-4)
    assert math.isclose(rmse_raw_pct, 6.7783, abs_tol=0.05)
    assert math.isclose(rmse_comp_pct, 27.2477, abs_tol=0.05)
    assert math.isclose(max_err_raw, 9.7710e-7, rel_tol=1e-3)
    assert math.isclose(max_err_comp, 3.6467e-6, rel_tol=1e-3)

    site_comp_i = export_comp_current()
    assert math.isclose(site_comp_i["stats"]["measMinMa"], float(i_meas.min()), abs_tol=1e-4)
    assert math.isclose(site_comp_i["stats"]["measMaxMa"], float(i_meas.max()), abs_tol=1e-4)
    assert math.isclose(site_comp_i["stats"]["compStartMa"], float(i_comp[0]), abs_tol=1e-4)
    assert math.isclose(site_comp_i["stats"]["compMinMa"], float(i_comp.min()), abs_tol=1e-4)
    assert math.isclose(site_comp_i["stats"]["compEndMa"], float(i_comp[-1]), abs_tol=1e-4)

    return {
        "lin": (r_lin, i_lin_actual, i_lin_fit, e_lin, i_quad_fit, e_quad, nl_lin, nl_quad),
        "stat2": (r_stat2, i_stat2, 15e3, i_fresh_opt),
        "comp": {
            "t": t_comp,
            "err_raw": err_raw,
            "err_comp": err_comp,
            "rmse_raw_pct": rmse_raw_pct,
            "rmse_comp_pct": rmse_comp_pct,
            "i_true": i_true,
            "i_meas": i_meas,
            "i_comp": i_comp,
            "site_comp_i": site_comp_i,
            "site_t": np.asarray(site_core["comp"]["t"], dtype=float),
        },
    }


def _envelope_series(
    t: np.ndarray, y: np.ndarray, step: int = 20
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute exact per-window [min, max] envelope matching export_comp_current."""
    n = len(t)
    indices = np.arange(0, n, step)
    half = step // 2
    lo = np.empty(len(indices), dtype=float)
    hi = np.empty(len(indices), dtype=float)
    for j, idx in enumerate(indices):
        lo_i = max(0, int(idx) - half)
        hi_i = n if int(idx) == n - 1 else min(n, int(idx) + half)
        window = y[lo_i:hi_i]
        lo[j] = float(window.min())
        hi[j] = float(window.max())
    return t[indices], lo, hi


def _step_preserving_indices(n: int, step: int = 20) -> np.ndarray:
    """Keep every `step`-th sample plus exact pre/post-step vertices at 4, 8, 12, 16 s."""
    base = set(range(0, n, step))
    for boundary in (4000, 8000, 12000, 16000):
        base.add(boundary - 1)
        base.add(boundary)
    base.add(n - 1)
    return np.array(sorted(base), dtype=int)


def build_linearity(data: tuple) -> list[Path]:
    """Build baseline linearity 2x2 figure matching the approved pilot layout."""
    r, i_act, i_lin, e_lin, i_quad, e_quad, nl_lin, nl_quad = data
    written: list[Path] = []
    for name, theme in THEMES.items():
        _apply_theme(theme, font_size=9.5)
        fig, ax = plt.subplots(
            2, 2, figsize=(8.0, 5.2), facecolor=theme["bg"], layout="constrained"
        )
        rows = [
            (i_lin, e_lin, nl_lin, "Linear fit", theme["b"]),
            (i_quad, e_quad, nl_quad, "Quadratic fit", theme["c"]),
        ]
        for row, (fit, err, nl, lab, col) in enumerate(rows):
            left, right = ax[row]
            for axis in (left, right):
                axis.set_facecolor(theme["bg"])
                axis.set_xscale("log")
                axis.grid(True, which="both", color=theme["grid"], lw=0.5)
                axis.set_xlabel(r"Soil resistance $R_{\mathrm{soil}}$ ($\Omega$)")
            left.set_yscale("symlog", linthresh=1e-3)
            left.plot(r, i_act * 1e3, color=theme["a"], lw=1.8, label="Model response")
            left.plot(r, fit * 1e3, "--", color=col, lw=1.5, label=lab)
            left.set_ylabel(r"Output current $I_{\mathrm{out}}$ (mA)")
            left.legend(frameon=False, fontsize=8.5)
            left.set_title(f"{lab} to the static response", loc="left", fontsize=10.0)
            right.plot(r, err * 1e3, color=col, lw=1.8)
            right.axhline(0.0, color=theme["grid"], lw=1.0)
            right.set_ylabel("Fit error (mA)")
            right.set_title(f"{lab} error: {nl:.1f}% FSO non-linearity", loc="left", fontsize=10.0)
        written.append(_save_svg(fig, "linearity-error", name, theme["bg"]))
        plt.close(fig)
    return written


def build_static_v2(data: tuple) -> list[Path]:
    """Build optimized static calibration log-log figure (K_cell = 0.1)."""
    r, i_amp, r_fresh, i_fresh = data
    written: list[Path] = []
    for name, theme in THEMES.items():
        _apply_theme(theme, font_size=10.5)
        fig, ax = plt.subplots(figsize=(7.6, 4.9), facecolor=theme["bg"], layout="constrained")
        ax.set_facecolor(theme["bg"])
        ax.loglog(
            r, i_amp, color=theme["a"], lw=2.2, label=r"Optimized ($K_{\mathrm{cell}} = 0.1$)"
        )
        ax.scatter(
            [r_fresh],
            [i_fresh],
            color=theme["b"],
            s=48,
            zorder=5,
            label=r"Fresh water ($15\;\mathrm{k}\Omega,\;66.7\;\mu\mathrm{A}$)",
        )
        ax.annotate(
            r"Fresh water: $66.7\;\mu\mathrm{A}$",
            xy=(r_fresh, i_fresh),
            xytext=(1.6e3, 1.3e-5),
            color=theme["fg"],
            fontsize=9.5,
            arrowprops={"arrowstyle": "->", "color": theme["b"], "lw": 1.2},
        )
        ax.set_xlim(1.0, 1e6)
        ax.set_ylim(1e-6, 1.0)
        ax.grid(True, which="both", color=theme["grid"], lw=0.5)
        ax.set_xlabel(r"Soil resistance $R_{\mathrm{soil}}$ ($\Omega$)")
        ax.set_ylabel(r"Peak output current $I_{\mathrm{peak}}$ (A)")
        ax.set_title(
            r"Optimized static calibration ($K_{\mathrm{cell}} = 0.1\;\mathrm{cm}^{-1}$, "
            r"$f_{\mathrm{ex}} = 1\;\mathrm{kHz}$)",
            loc="left",
            fontsize=11.0,
        )
        ax.legend(frameon=False, loc="upper right", fontsize=9.5)
        written.append(_save_svg(fig, "static-response-optimized", name, theme["bg"]))
        plt.close(fig)
    return written


def build_error_vs_time(comp: dict) -> list[Path]:
    """Build 20 s EC estimation error chart with exact noise envelope and step peaks."""
    t = comp["t"]
    err_raw_us = comp["err_raw"] * 1e6
    err_comp_us = comp["err_comp"] * 1e6
    t_env, raw_lo, raw_hi = _envelope_series(t, err_raw_us, step=20)
    idx_c = _step_preserving_indices(len(t), step=20)

    written: list[Path] = []
    for name, theme in THEMES.items():
        _apply_theme(theme, font_size=10.5)
        fig, ax = plt.subplots(figsize=(7.6, 4.9), facecolor=theme["bg"], layout="constrained")
        ax.set_facecolor(theme["bg"])
        ax.fill_between(
            t_env,
            raw_lo,
            raw_hi,
            color=theme["b"],
            alpha=0.35,
            lw=0.6,
            label=f"Raw error band (RMSE {comp['rmse_raw_pct']:.2f}%)",
        )
        ax.axhline(0.0, color=theme["muted"], ls="--", lw=1.0)
        ax.plot(
            t[idx_c],
            err_comp_us[idx_c],
            color=theme["a"],
            lw=1.9,
            label=f"Compensated 5 s window (RMSE {comp['rmse_comp_pct']:.2f}%)",
        )
        ax.set_xlim(0.0, 20.0)
        ax.set_ylim(-4.0, 4.0)
        ax.grid(True, color=theme["grid"], lw=0.5)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel(r"EC estimation error ($\mu$S/cm)")
        ax.set_title(
            "EC estimation error over 20 s stepped trajectory (30 dB SNR, 8% drift)",
            loc="left",
            fontsize=11.0,
        )
        ax.legend(frameon=False, loc="lower left", fontsize=9.5)
        written.append(_save_svg(fig, "error-vs-time", name, theme["bg"]))
        plt.close(fig)
    return written


def build_current_comparison(comp: dict) -> list[Path]:
    """Build 20 s current-domain signal chain chart matching site/assets/plates-data.js."""
    t = comp["t"]
    site_t = comp["site_t"]
    comp_i = comp["site_comp_i"]
    idx_c = _step_preserving_indices(len(t), step=20)

    written: list[Path] = []
    for name, theme in THEMES.items():
        _apply_theme(theme, font_size=10.5)
        fig, ax = plt.subplots(figsize=(7.6, 4.9), facecolor=theme["bg"], layout="constrained")
        ax.set_facecolor(theme["bg"])
        ax.fill_between(
            site_t,
            comp_i["measLo"],
            comp_i["measHi"],
            color=theme["b"],
            alpha=0.35,
            lw=0.6,
            label="Measured (noisy + 8% drift)",
        )
        ax.plot(
            t[idx_c],
            comp["i_true"][idx_c],
            color=theme["fg"],
            lw=1.9,
            label="True current",
        )
        ax.plot(
            t[idx_c],
            comp["i_comp"][idx_c],
            color=theme["a"],
            lw=2.0,
            label="Compensated (5 s window)",
        )
        ax.set_xlim(0.0, 20.0)
        ax.set_ylim(0.0, 0.12)
        ax.grid(True, color=theme["grid"], lw=0.5)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Output current (mA)")
        ax.set_title(
            "Current signal chain over 20 s (true, noisy + drift, compensated)",
            loc="left",
            fontsize=11.0,
        )
        ax.legend(frameon=False, loc="upper left", fontsize=9.5)
        written.append(_save_svg(fig, "current-comparison", name, theme["bg"]))
        plt.close(fig)
    return written


def main() -> None:
    datasets = _load_and_verify_all()
    outputs: list[Path] = []
    outputs.extend(build_linearity(datasets["lin"]))
    outputs.extend(build_static_v2(datasets["stat2"]))
    outputs.extend(build_error_vs_time(datasets["comp"]))
    outputs.extend(build_current_comparison(datasets["comp"]))
    for path in outputs:
        size_kb = path.stat().st_size / 1024.0
        print(f"Wrote {path.relative_to(REPO_ROOT)} ({size_kb:.1f} KiB)")


if __name__ == "__main__":
    main()
