import math

import numpy as np
import pytest

from stockanalysis.supplychain.inputs import load, load_sources
from stockanalysis.supplychain.linked import Linked
from stockanalysis.supplychain.supply_model import (SupplyModel, dies_per_wafer, effective_yield, load_vars,
                                                    ship, stages, summarize, validate_vars)


@pytest.fixture(scope="module")
def sm():
    return SupplyModel(load("nvda"))


@pytest.fixture(scope="module")
def sim(sm):
    return sm.simulate(n=4000, seed=1)


def test_model_file_passes_rules():
    assert validate_vars(load_vars(), load_sources()) == []


def test_wafer_geometry_and_yield():
    # 858 mm² 光罩极限的晶粒，300 mm 晶圆约 59 颗；面积越小颗数越多
    assert dies_per_wafer(858) == pytest.approx(70685.8 / 858 - 942.48 / math.sqrt(1716), rel=1e-4)
    assert dies_per_wafer(600) > dies_per_wafer(858)
    assert effective_yield(820, 0.0, 0.3) == pytest.approx(1.0)
    assert effective_yield(820, 0.1, 0.0) == pytest.approx(math.exp(-0.82))


def test_ship_respects_every_stage_and_demand(sm, sim):
    out = sim.out
    assert (out["b300"] <= sim.demand_b + 1e-9).all() and (out["rubin"] <= sim.demand_r + 1e-9).all()
    x = {k: sim.draws[k].to_numpy() for k in sim.draws}
    for a, cb, cr in stages(x, sm.gb, sim.demand_b, sim.demand_r).values():
        assert (out["b300"].to_numpy() * cb + out["rubin"].to_numpy() * cr <= a + 1e-6).all()


def test_rubin_first_rule_matches_linked_template(sm):
    # 只有载板一个环节、份额和供给取联动模板的 v4.1 值时，出货结构应和联动模板一致
    L = Linked(load("nvda"))
    r = L.run(L.defaults("v41"))
    sub = next(s for s in r.stages if s.key == "substrate")
    st = {"ABF": (np.float64(sub.nvda_alloc), np.float64(1.0), np.float64(L.m.sub_rubin))}
    b, ru = ship(st, r.demand_b300, r.demand_rubin)   # 联动模板的需求颗数由金额折算，和计划颗数差 1e-5
    assert (float(b), float(ru)) == pytest.approx((r.b300, r.rubin), abs=1e-6)


def test_eps_matches_template_for_same_units(sm):
    L = Linked(load("nvda"))
    r = L.run(L.defaults("v41"))
    from stockanalysis.supplychain.supply_model import econ
    assert econ(sm.m).eps(r.b300, r.rubin) == pytest.approx(r.eps, abs=1e-6)


def test_summary_is_consistent(sim):
    s = summarize(sim)
    assert s["eps"][10] <= s["eps"][50] <= s["eps"][90] <= s["eps_full_demand"] + 1e-9
    assert sum(s["binding_share"].values()) == pytest.approx(1.0)
    assert sum(b["share"] for b in s["eps_hist"]) == pytest.approx(1.0)
    assert s["mode_case"]["binding"] == "ABF 载板"


def test_tornado_puts_substrate_first(sm):
    t = sm.tornado()
    assert t.iloc[0]["key"] == "abf_gap"


def test_report_and_page_files(tmp_path):
    from stockanalysis.supplychain.supply_model_report import build, json_files, render_markdown
    r = build(load("nvda"), n=2000)
    md = render_markdown(r)
    assert "ABF 载板" in md and "## 输入变量" in md and "SM-GUESS" in md
    files = json_files(r)
    assert set(files) == {"summary.json", "stages.json", "tornado.json", "eps_hist.json", "variables.json",
                          "shares.json", "backtest.json"}
    assert all("rows" in f and "meta" in f for f in files.values())
    assert files["summary.json"]["rows"][0]["binding_top"] == "ABF 载板"
    assert all(row["base_eps"] == files["tornado.json"]["rows"][0]["base_eps"] for row in files["tornado.json"]["rows"])



def test_share_history_sums_to_one_per_tier_year():
    from collections import defaultdict
    from stockanalysis.supplychain.supply_model_report import share_rows
    tot = defaultdict(float)
    for r in share_rows():
        tot[(r["tier"], r["year"])] += r["share"]
    assert all(abs(v - 1) < 0.02 for v in tot.values()), tot


def test_backtest_rows_back_out_packages_per_wafer():
    from stockanalysis.supplychain.nvidia import Nvidia
    from stockanalysis.supplychain.supply_model_report import backtest_rows
    rows = {r["year"]: r for r in backtest_rows(Nvidia(load("nvda")))}
    assert rows[2025]["ppw_mid"] == pytest.approx(4.48 / 434 * 1000, abs=0.05)
    assert rows[2025]["ppw_low"] <= rows[2025]["ppw_mid"] <= rows[2025]["ppw_high"]
    assert rows[2025]["rev_per_gpu_k_mid"] == pytest.approx(162.36 / 4.48, abs=0.05)
    assert rows[2026]["rev_per_gpu_k_mid"] is None


def test_hbm_and_substrate_use_own_need_times_fill(sm):
    x = sm.mode_inputs()
    st = stages(x, sm.gb, *sm.demand)
    need = sum(sm.demand) * sm.gb * 8 / 1000
    assert st["HBM 总量"][0] == pytest.approx(need * min(1, x["hbm_fill"] * x["hbm_priority"]))
    sub_need = sm.demand[0] + sm.demand[1] * x["rubin_sub_idx"]
    assert st["ABF 载板"][0] == pytest.approx(sub_need * min(1, (1 - x["abf_gap"]) * x["abf_priority"]))


def test_cowos_factor_is_geometry_times_calibration_times_timing(sm):
    from stockanalysis.supplychain.nvidia import Nvidia
    from stockanalysis.supplychain.supply_model import cowos_ppw
    from stockanalysis.supplychain.supply_model_report import backtest_rows
    x = sm.mode_inputs()
    b, r = cowos_ppw(x)
    assert b == pytest.approx(x["cowos_geo_b300"] * x["cowos_calib"] * x["cowos_timing"])
    assert r < b                                                  # Rubin 中介层更大，每片封得更少
    rows = {row["year"]: row for row in backtest_rows(Nvidia(load("nvda")))}
    for y in (2024, 2025):                                        # 三项相乘回到每片实际封装颗数
        row = rows[y]
        assert row["geo"] * row["timing"] * row["calib"] == pytest.approx(row["ppw_mid"], abs=0.15)
    lo, hi = sm.vars["cowos_timing"].low, sm.vars["cowos_timing"].high
    assert lo <= min(rows[2024]["timing"], rows[2025]["timing"]) + 1e-9 and hi >= 0.95
