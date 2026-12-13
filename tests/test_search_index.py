"""Quality of "Ask the paper": the top three passages must hold the answer on the right page."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

pytest.importorskip("onnxruntime")
sys.path.insert(0, str(REPO / "scripts"))
from build_search_index import Embedder, embed_text, load_vectors, rank  # noqa: E402

# (question, PDF pages that answer it, regex the answering passage must match)
QUESTIONS: list[tuple[str, set[int], str]] = [
    ("What excitation frequency prevents electrode polarization?", {1}, r"1\s?kHz"),
    ("What generalized coordinate is used in the Lagrangian derivation?", {1}, r"charge\s+q\(t\)"),
    (
        "What are the baseline lead inductance and double-layer capacitance?",
        {1, 2},
        r"3\s?µH.*10\s?µF|Lead Inductance.*3\s?µH",
    ),
    ("What is the natural frequency of the baseline sensor?", {1, 2, 3}, r"29\.06\s?kHz"),
    (
        "How much does the damping ratio vary between salty and fresh water?",
        {1, 2},
        r"136,?931",
    ),
    ("What is the baseline non-linearity error in percent FSO?", {1, 2, 3}, r"76\.8%\s*FSO"),
    ("What is the baseline output current in fresh water?", {1, 2, 3}, r"6\.67\s?µA"),
    ("What is the -3 dB bandwidth of the baseline Bode plot?", {3}, r"1\s?MHz"),
    (
        "How is the cell constant reduced from 1.0 to 0.1?",
        {3},
        r"inter-electrode spacing.*surface area",
    ),
    (
        "Why does reducing the cell constant improve response time even when capacitance doubles?",
        {3},
        r"20\s?µF.*5×|5×\s+speed",
    ),
    ("What is the capacitive reactance at 1 kHz for the optimized sensor?", {3}, r"7\.96\s?Ω"),
    (
        "What noise SNR and drift amplitude are used in the impairment model?",
        {4},
        r"30\s?dB.*0\.08|30\s?dB.*8%",
    ),
    (
        "How many samples are in the short and long moving average windows?",
        {4},
        r"500\s+samples.*5000\s+samples",
    ),
    (
        "Why did the 5 s filter increase full-trajectory RMSE to 27.25%?",
        {4, 5},
        r"27\.25%|step over-smoothing|triangular transient",
    ),
    (
        "Which commercial sensor achieved the highest weighted score?",
        {1, 5, 6},
        r"Atlas.*9\.00|9\.00/10",
    ),
    (
        "How much does soil electrical conductivity vary with temperature?",
        {6},
        r"2%/°C",
    ),
]
MIN_HIT_RATE = 0.75


@pytest.fixture(scope="module")
def setup():
    index = json.loads((REPO / "site" / "search-index.json").read_text(encoding="utf-8"))
    return index, load_vectors(index), Embedder()


def test_index_shape(setup) -> None:
    index, vectors, _ = setup
    assert vectors.shape == (len(index["passages"]), 384)
    assert {p["doc"] for p in index["passages"]} == {"Soil_EC_Sensor_Design.pdf"}


def test_index_matches_the_model(setup) -> None:
    """A stale or hand-edited index fails: stored vectors must match fresh embeddings."""
    index, vectors, embed = setup
    for i in (0, len(index["passages"]) // 2, len(index["passages"]) - 1):
        p = index["passages"][i]
        fresh = embed([embed_text(p)])[0]
        assert float(fresh @ vectors[i]) > 0.97, p["section"]


def test_hit_at_3(setup) -> None:
    index, vectors, embed = setup
    items = index["passages"]
    queries = embed([q for q, _, _ in QUESTIONS])
    misses = []
    for (question, pages, needle), query in zip(QUESTIONS, queries, strict=True):
        top = [items[i] for i in rank(question, query, items, vectors)[:3]]
        hit = any(p["page"] in pages and re.search(needle, p["text"], re.IGNORECASE) for p in top)
        if not hit:
            misses.append(question)
    rate = 1 - len(misses) / len(QUESTIONS)
    print(f"hit@3 = {rate:.3f} ({len(QUESTIONS) - len(misses)}/{len(QUESTIONS)}); missed: {misses}")
    assert rate >= MIN_HIT_RATE, misses
