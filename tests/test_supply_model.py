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
    for a, cb, cr in stages(x, sm.gb).values():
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
    assert t.iloc[0]["key"] == "abf_supply"
    assert set(t.loc[t["swing"] > 1e-9, "key"]) <= {"abf_supply", "nvda_abf_share", "rubin_sub_idx"}


def test_report_and_page_files(tmp_path):
    from stockanalysis.supplychain.supply_model_report import build, json_files, render_markdown
    r = build(load("nvda"), n=2000)
    md = render_markdown(r)
    assert "ABF 载板" in md and "## 输入变量" in md and "SM-GUESS" in md
    files = json_files(r)
    assert set(files) == {"summary.json", "stages.json", "tornado.json", "eps_hist.json", "variables.json"}
    assert all("rows" in f and "meta" in f for f in files.values())
    assert files["summary.json"]["rows"][0]["binding_top"] == "ABF 载板"
    assert all(row["base_eps"] == files["tornado.json"]["rows"][0]["base_eps"] for row in files["tornado.json"]["rows"])
