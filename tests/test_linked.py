from dataclasses import replace

import pytest

from stockanalysis.supplychain.inputs import load
from stockanalysis.supplychain.linked import Linked
from stockanalysis.supplychain.linked_report import render_linked
from stockanalysis.supplychain.nvidia import Nvidia


@pytest.fixture(scope="module")
def L():
    return Linked(load("nvda"))


@pytest.fixture(scope="module")
def S():
    return Nvidia(load("nvda")).scenarios()


def test_defaults_reproduce_center_and_cost_cases(L, S):
    a = L.defaults("v41")
    assert a.demand_growth == pytest.approx(0.75)
    for tag, kw in [("C'-cost", {}), ("C'-low", {"cost_case": "low"}), ("C'-str", {"cost_case": "stress"}),
                    ("C-cost", {"rubin_ratio": L.m.asp_rubin / L.m.asp_b300})]:
        r = L.run(replace(a, **kw))
        assert r.eps == pytest.approx(S[tag].eps, abs=1e-3), tag
        assert r.gm == pytest.approx(S[tag].gm, abs=1e-5), tag
        assert r.rev == pytest.approx(S[tag].rev, abs=0.01), tag
    r = L.run(a)
    assert r.binding == "ABF 载板"
    assert (r.b300, r.rubin) == pytest.approx(L.m.mix_b, abs=1e-3)       # 情景 B 的结构


def test_proportional_mix_reproduces_v41_shipments(L):
    r = L.run(replace(L.defaults("v41"), mix_rule="proportional"))
    assert (r.b300, r.rubin) == pytest.approx((L.m.ship_b300, L.m.ship_rubin), abs=1e-3)


def test_allocation_rules_agree_at_plan_demand_and_differ_elsewhere(L):
    a = L.defaults("v41")
    fixed, prop = L.run(replace(a, allocation="fixed_share")), L.run(replace(a, allocation="proportional"))
    assert fixed.eps == pytest.approx(prop.eps, abs=1e-3)
    hi = replace(a, demand_growth=1.05)
    assert L.run(replace(hi, allocation="proportional")).rev > L.run(replace(hi, allocation="fixed_share")).rev


def test_below_kink_shipments_equal_demand_and_revenue_rises_with_demand(L):
    a = L.defaults("v41")
    k = L.kink(a)
    assert 0.39 < k < 0.40          # 固定份额：载板只够计划的 78.8%，和只按出货量的 39.7% 一致
    low = L.run(replace(a, demand_growth=k - 0.05))
    assert low.binding is None and low.fill == pytest.approx(1.0)
    revs = [r.rev for r in L.demand_curve(a)]
    assert revs == sorted(revs)


def test_fixed_share_caps_substrate_above_kink(L):
    a = L.defaults("v41")
    caps = []
    for g in (0.6, 0.9, 1.2):
        r = L.run(replace(a, demand_growth=g))
        sub = next(s for s in r.stages if s.key == "substrate")
        caps.append(sub.nvda_used)
    assert caps == pytest.approx([L.m.s_nv] * 3, abs=1e-6)


@pytest.mark.parametrize("kw", [
    {"supply_override": {"substrate": 12.658 * 1.2}},
    {"supply_override": {"hbm": 25.0}},
    {"mix_rule": "proportional", "supply_override": {"cowos": 1100.0}},
    {"allocation": "proportional", "demand_growth": 1.2},
])
def test_no_stage_uses_more_than_allocated(L, kw):
    r = L.run(replace(L.defaults("v41"), **kw))
    for s in r.stages:
        assert s.nvda_used <= s.nvda_alloc + 1e-6, s.label
    assert r.b300 <= r.demand_b300 + 1e-9 and r.rubin <= r.demand_rubin + 1e-9


def test_more_substrate_moves_binding_to_next_stage(L):
    r = L.run(replace(L.defaults("v41"), supply_override={"substrate": 12.658 * 1.2}))
    assert r.binding == "HBM"
    assert r.eps > L.run(L.defaults("v41")).eps


def test_invalid_assumptions_rejected(L):
    with pytest.raises(ValueError):
        replace(L.defaults("v41"), allocation="auction")


def test_report_renders_with_both_curves(L):
    md = render_linked(load("nvda"))
    assert "13.93" in md and "16.19" in md and "按订单比例分" in md and "固定份额" in md
    assert "## 数据来源与核验状态" in md and "capacity.hbm_2027_hana_bngb" in md


# ---------- 公开产能口径 ----------

def test_public_supply_follows_recorded_formulas(L):
    d = L.ds
    pub = L.public_supply()
    assert pub["substrate"] == pytest.approx(d["supply.substrate_demand_plan_2027"] * (1 - 0.093))
    assert pub["hbm"] == pytest.approx(39.2)
    assert pub["cowos"] == pytest.approx((2730 + 55 * 12) * 0.70)
    assert d["capacity.hbm_2027_ubs_bngb"] == pytest.approx((23.0 + 23.1) / 0.80)


def test_public_default_is_the_template_default(L):
    a = L.defaults()
    assert a.supply_basis == "public"
    r = L.run(a)
    assert r.binding == "ABF 载板"
    assert r.fill == pytest.approx(0.936, abs=1e-3)
    assert r.eps == pytest.approx(16.19, abs=0.01)


def test_public_basis_with_v41_substrate_gap_reproduces_center(L, S):
    # 载板短缺取 v4.1 的 1 − 12.658 / 16.703 时，HBM 和 CoWoS 都不紧，结果应回到中心情景
    d = L.ds
    gap = 1 - d["supply.substrate_supply_2027"] / d["supply.substrate_demand_plan_2027"]
    r = L.run(replace(L.defaults(), abf_gap=gap))
    assert r.eps == pytest.approx(S["C'-cost"].eps, abs=1e-3)


def test_invalid_supply_basis_rejected(L):
    with pytest.raises(ValueError):
        replace(L.defaults(), supply_basis="guess")
