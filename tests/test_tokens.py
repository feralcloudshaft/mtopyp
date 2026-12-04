# 📡 free trading signals — daily picks: https://194-242-56-10.sslip.io/m/gh
"""Token budget of a model request.

System One providers tokenise and bill the shared `state` once per question, so the cost of one
request is roughly n_questions x state + questions. These tests pin that cost on a fully populated
synthetic market and check that compacting the state lost no information."""

import json
import math
import random
import time

import pytest

from ctb import features
from ctb.config import Settings
from ctb.features import build_state, mirror_state, tf_block, trend_rows
from ctb.kairos.questions import QUESTION_SET_VERSION, build_questions
from ctb.market.store import Bar, MarketStore

# perp-v2.0 on the same synthetic market: state 5609 chars, questions 5283 chars, 7 questions.
BASELINE_BILLED_CHARS = 7 * 5609 + 5283
COSTS = {"reference_bp": 15.0, "target_bp": 14.0, "stop_bp": 16.0, "time_bp": 15.0}


class FakeModels:
    def vol(self, symbol, tf, horizon):
        class G:
            def horizon_sigma(self, h):
                return 0.0011 * math.sqrt(h)
        return {"garch": G(), "sigma_bar_bp": 11.2, "sigma_horizon_bp": 54.8, "uncond_sigma_bar_bp": 10.1,
                "vol_percentile": 0.63, "persistence": 0.962}

    def regime(self, symbol, tf, horizon):
        return {"regime": "trend_up_normal_vol", "trend": "up", "vol": "normal", "efficiency_ratio": 0.41}

    def events(self, symbol, tf, horizon):
        return ["volume_spike", "range_break_up"]

    def bar_event_history(self, symbol, tf):
        return {}


def _store() -> MarketStore:
    rnd = random.Random(7)
    store = MarketStore(["BTCUSDT", "ETHUSDT"])
    now = int(time.time() * 1000)
    for sym in store.symbols:
        st = store[sym]
        for tf, mins in (("1", 1), ("5", 5), ("15", 15), ("60", 60), ("240", 240)):
            p = 100.0
            for i in range(900):
                o = p
                p = p * (1 + rnd.gauss(0.0001, 0.003 * math.sqrt(mins / 5)))
                st.bars[tf].append(Bar(now - (900 - i) * mins * 60000, o, max(o, p) * 1.001, min(o, p) * 0.999, p, rnd.uniform(800, 1500), 0.0))
        last = st.bars["5"][-1].c
        st.ticker = {"lastPrice": str(last), "markPrice": str(last * 1.0001), "indexPrice": str(last),
                     "fundingRate": "0.0001", "price24hPcnt": "0.0123"}
        st.bids = [(last * (1 - k * 0.0002), 5.0) for k in range(1, 30)]
        st.asks = [(last * (1 + k * 0.0002), 4.0) for k in range(1, 30)]
        st.book_ts = time.time()
        st.stream_since_ms = now - 3 * 3600_000
        for k in range(180):
            st.add_trade(now - k * 60000, "Buy" if k % 3 else "Sell", 3.0, last, 50_000)
            st.liquidations.append((now - k * 60000, "Buy" if k % 2 else "Sell", 1200.0))
        st.oi_history = [(now - k * 300_000, 1e6 * (1 + 0.001 * k)) for k in range(60, -1, -1)]
        st.ls_ratio = [(now - k * 300_000, 0.55 + 0.001 * k, 0.45) for k in range(30, -1, -1)]
        st.funding_history = [(now - k * 8 * 3600_000, 0.0001) for k in range(3, 0, -1)]
    store.context["fear_greed"] = {"value": 61, "week_ago": 55}
    store.context["macro"] = {"SPX_fut": {"chg_8h_pct": 0.21}, "DXY": {"chg_8h_pct": -0.05}, "VIX": {"chg_8h_pct": 1.3}}
    store.context["news"] = [{"symbols": ["ETHUSDT"], "market_wide": True, "published_ts": time.time() - 600 * (i + 1),
                              "first_seen_ts": time.time(), "source": "CoinDesk",
                              "title": "Ether options open interest climbs to record ahead of quarterly expiry, traders eye volatility"}
                             for i in range(3)]
    return store


@pytest.fixture(scope="module")
def built():
    store = _store()
    state, meta = build_state(store, "ETHUSDT", Settings(), models=FakeModels(), costs=COSTS)
    return store, state, meta


def _chars(x) -> int:
    return len(json.dumps(x, separators=(",", ":")))


def test_request_cost_is_at_least_30pct_below_v2_0(built):
    _, state, meta = built
    qs = build_questions(meta["sl_bp"], meta["tp_bp"], meta["horizon_min"])
    billed = len(qs) * _chars(state) + _chars(qs)
    assert billed <= 0.70 * BASELINE_BILLED_CHARS, f"{billed} billed chars vs baseline {BASELINE_BILLED_CHARS}"


def test_trend_table_keeps_every_indicator(built):
    store, state, _ = built
    rows = trend_rows(state)
    assert set(rows) == {"5m", "15m", "1h", "4h"}
    for label, tf in (("5m", "5"), ("15m", "15"), ("1h", "60"), ("4h", "240")):
        assert rows[label] == tf_block(store["ETHUSDT"], tf)


def test_trend_rows_reads_the_legacy_format():
    legacy = {"trend_by_timeframe": {"1h": {"price_vs_ema20_pct": 0.4, "rsi14": 55.0}}}
    assert trend_rows(legacy)["1h"]["price_vs_ema20_pct"] == 0.4
    assert trend_rows({}) == {}


def test_mirror_flips_the_trend_table_and_is_involutive(built):
    _, state, _ = built
    rows, mrows = trend_rows(state), trend_rows(mirror_state(state))
    for tf, r in rows.items():
        m = mrows[tf]
        assert m["price_vs_ema50_pct"] == -r["price_vs_ema50_pct"]
        assert m["rsi14"] == pytest.approx(100 - r["rsi14"])
        assert m["bollinger_position_0_to_1"] == pytest.approx(1 - r["bollinger_position_0_to_1"])
        assert m["atr14_pct"] == r["atr14_pct"]
    back = trend_rows(mirror_state(mirror_state(state)))
    for tf, r in rows.items():
        assert back[tf] == pytest.approx(r)


def test_labeller_reads_the_1h_ema_from_the_columnar_table(built):
    from ctb.evaluation.labeler import label_decision

    _, state, meta = built
    pve = trend_rows(state)["1h"]["price_vs_ema20_pct"]
    ema = 100 / (1 + pve / 100)
    t0 = 1_800_000_000_000  # minute-aligned ms
    path = [(t0 + i * 60000, 100, 100.01, 99.99, ema) for i in range(meta["horizon_min"])]  # ends on the EMA
    d = {"ts": t0 / 1000, "price": 100.0, "sl_bp": meta["sl_bp"], "tp_bp": meta["tp_bp"], "horizon_min": meta["horizon_min"], "state_json": state}
    lab = label_decision(d, path)
    assert lab and lab["reverted_to_ema"] is True


def test_trade_plan_states_each_distance_once(built):
    _, state, meta = built
    plan = state["trade_plan"]
    assert plan["stop_distance_pct"] == round(meta["sl_bp"] / 100, 3)
    assert plan["target_distance_pct"] == round(meta["tp_bp"] / 100, 3)
    assert not any(k.startswith(("long_", "short_")) for k in plan)


def test_flow_score_still_reads_the_state(built):
    _, _, meta = built
    assert meta["flow_score"] is not None


def test_v2_1_question_set_drops_mean_reversion():
    qs = build_questions(60, 100, 120)
    assert QUESTION_SET_VERSION == "perp-v2.1"
    assert "mean_reversion" not in qs and "setup_quality" in qs and len(qs) == 6


def test_mirror_pair_is_opt_in(monkeypatch):
    monkeypatch.delenv("CTB_SYMMETRIZE", raising=False)
    assert Settings().symmetrize is False


def test_no_unused_glossary_entries(built):
    _, state, _ = built
    body = json.dumps({k: v for k, v in state.items() if k != "glossary"})
    for term in state["glossary"]:
        assert term == "null" or term in body, term
    assert features.STATE_GLOSSARY  # one shared definition, not rebuilt per call


# ---------------------------------------------------------------- state ablations (cut only with evidence)
def test_state_ablations_shrink_the_state_and_stamp_the_version():
    from ctb.kairos.questions import qset_version

    store = _store()
    full, _ = build_state(store, "ETHUSDT", Settings(), models=FakeModels(), costs=COSTS)
    s = Settings(state_glossary=False, state_timeframes=["15m", "1h"])
    lean, _ = build_state(store, "ETHUSDT", s, models=FakeModels(), costs=COSTS)
    assert "glossary" not in lean and set(trend_rows(lean)) == {"15m", "1h"}
    assert _chars(lean) < _chars(full)
    assert qset_version(s) == "perp-v2.1+noglossary+tf=15m.1h"


def test_default_settings_keep_the_plain_version():
    from ctb.kairos.questions import qset_version

    assert qset_version(Settings()) == QUESTION_SET_VERSION


# ---------------------------------------------------------------- measured cost per version
def _row(db, qset, tokens, probe=None, state=None, questions=None, nbytes=1000):
    db.insert("decisions", {"ts": time.time(), "symbol": "X", "qset_version": qset, "probe": probe,
                            "usage_json": {"input_tokens": tokens}, "request_bytes": nbytes,
                            "state_json": state, "questions_json": questions})


def test_token_cost_compares_versions_per_decision(tmp_path):
    from ctb.db import DB
    from ctb.evaluation.metrics import token_cost

    db = DB(tmp_path / "t.db")
    st, qs = {"a": "x" * 700}, {f"q{i}": {"instructions": "y" * 50} for i in range(6)}
    for _ in range(4):
        _row(db, "perp-v2.0", 14000)
        _row(db, "perp-v2.0", 14000, probe="mirror_pair")  # mirror pair doubled every decision
    for _ in range(4):
        _row(db, "perp-v2.1", 10000, state=st, questions=qs)
    _row(db, "perp-v2.1", 10000, probe="repeat")
    tc = token_cost(db)
    old, new = tc["by_qset"]["perp-v2.0"], tc["by_qset"]["perp-v2.1"]
    assert old["input_tokens_per_request"] == 14000 and old["input_tokens_per_decision"] == 28000
    assert new["input_tokens_per_decision"] == 12500  # 4 decisions + 1 probe
    assert new["change_vs_previous_pct"] == pytest.approx(100 * (12500 / 28000 - 1), abs=0.1)
    # one shared state instead of one per question: (state + q) / (6 state + q)
    sc = new["shared_context_saving_est"]
    assert 0.7 < sc < 0.85
    assert tc["by_qset"]["perp-v2.0"]["shared_context_saving_est"] is None  # no stored states to measure


def test_token_cost_is_empty_without_usage(tmp_path):
    from ctb.db import DB
    from ctb.evaluation.metrics import token_cost

    assert token_cost(DB(tmp_path / "t.db")) == {"by_qset": {}}


def test_report_states_cost_and_shared_context_saving(tmp_path):
    from ctb.db import DB
    from ctb.evaluation import metrics
    from ctb.evaluation.report import observations

    db = DB(tmp_path / "t.db")
    st, qs = {"a": "x" * 700}, {f"q{i}": {"instructions": "y" * 50} for i in range(6)}
    for _ in range(3):
        _row(db, "perp-v2.0", 14000)
    for _ in range(3):
        _row(db, "perp-v2.1", 10000, state=st, questions=qs)
    text = "\n".join(observations(metrics.compute(db)))
    assert "Cost `perp-v2.1`: 10000 input tokens per request" in text and "-28.6% per decision" in text
    assert "sending it once per request would cut `perp-v2.1`" in text


def test_a_new_model_input_version_starts_a_new_run(tmp_path):
    from ctb import runs
    from ctb.db import DB

    db = DB(tmp_path / "t.db")
    r1 = runs.ensure(db, Settings())
    assert runs.ensure(db, Settings())["id"] == r1["id"]  # same input: a restart keeps the run
    r2 = runs.ensure(db, Settings(state_glossary=False))
    assert r2["id"] != r1["id"] and r2["config_json"]["qset"].endswith("+noglossary")
    runs.define_history(db, [("legacy", 0, None, {}, "")])  # runs from before qset was recorded are kept
    assert runs.ensure(db, Settings())["name"] == "legacy"
