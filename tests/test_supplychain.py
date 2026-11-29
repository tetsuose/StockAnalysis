"""供应链情景引擎：锁住 v8 中性情景和关键已核验数字，检查数据规则和未核验标记（AMD 定价输入）。
报告、CLI 和隐含股价隔离的测试在 test_supplychain_reports.py。

期望值来自「晶圆到利润」系列 01-substrate-limit/materials/v8-eps-scenarios-output.txt（v8-2，2026-11-29）
和 wafer-model-v4 存储层输出（outputs/memory_v4_1/summary.csv）。测试只读 data/supplychain/（入库），不读仓库外的文件。
"""

import pytest

from stockanalysis.supplychain import DATASETS, amd, implied
from stockanalysis.supplychain import inputs as I
from stockanalysis.supplychain import memory as mem
from stockanalysis.supplychain.nvidia import CENTER, Nvidia


@pytest.fixture
def nv():
    return Nvidia(I.load("nvda"))


@pytest.fixture
def memds():
    return I.load("memory")


def f1(x):
    return f"{x:.1f}"


def f2(x):
    return f"{x:.2f}"


# ---------------------------------------------------------------- 数据规则

def test_data_files_pass_validation():
    sources = I.load_sources()
    assert I.validate_sources(sources) == []
    for name in sorted(set(DATASETS.values())):
        assert I.validate(I.load(name), sources) == [], name


def test_validation_catches_bad_entries():
    sources = {"S1": {"title": "t", "date": "2026-01-01", "basis": "一手", "record": "r"}}
    bad = {
        "a": I.Input("a", 1.0, "x", "verified", "一手", (), "2026-01-01"),               # 没有来源
        "b": I.Input("b", 1.0, "x", "derived", "推算", ("S1",), "2026-01-01"),           # 没有算式
        "c": I.Input("c", float("nan"), "x", "verified", "一手", ("S1",), "2026-01-01"),  # 占位却标已核验
        "d": I.Input("d", 1.0, "x", "verified", "假设", ("S1",), "2026-01-01"),          # 状态和来源层级不符
        "e": I.Input("e", 1.0, "x", "unverified", "假设", ("NOPE",), "2026-01-01", note="n"),  # 来源不存在
        "f": I.Input("f", 1.0, "x", "maybe", "一手", ("S1",), "2026-01-01"),              # 状态不合法
    }
    problems = I.validate(I.Dataset("t", {}, bad), sources)
    for key in "abcdef":
        assert any(f"t:{key}：" in p for p in problems), key


# ---------------------------------------------------------------- 英伟达：中性情景 C'-cost

def test_center_scenario_cprime_cost_locked(nv):
    c = nv.scenarios()[CENTER]
    assert CENTER == "C'-cost"
    assert f1(c.rev) == "633.8"                       # 十亿美元
    assert f"{c.growth * 100:.1f}" == "49.6"          # 对公司口径约 75%
    assert f"{c.gm * 100:.2f}" == "71.15"             # 成本推导毛利率，中心成本
    assert f2(c.eps) == "13.93"
    assert f"{(c.eps / nv.cons_eps - 1) * 100:.1f}" == "-16.2"
    assert nv.rubin_ratio == 2.0                      # 中心倍数取外部估计 2.0
    assert f"{nv.asp_rubin / nv.asp_b300:.2f}" == "2.44"   # 公司计划倒推，不作中心
    m = implied.nvda_multiple(nv.ds)
    assert f"{m.value:.4f}" == "8.9886"               # 149.30 ÷ 16.61
    assert f1(m.implied(c.eps)) == "125.2"
    assert f"{m.change(c.eps) * 100:.1f}" == "-16.2"


V8_MAIN_TABLE = [  # (情景, 收入, 增长 %, 毛利率 %, 每股盈利, 8.9886 倍对应)  framework-v8 §5 / 脚本输出第 1、2、12 节
    ("A", "591.7", "39.7", "71.50", "12.97", "116.6"),
    ("B", "632.6", "49.3", "71.50", "13.97", "125.6"),
    ("C", "722.2", "70.5", "72.50", "16.42", "147.6"),
    ("C1", "722.2", "70.5", "71.50", "16.17", "145.3"),
    ("C-low", "722.2", "70.5", "73.70", "16.71", "150.2"),
    ("C-cost", "722.2", "70.5", "71.63", "16.20", "145.6"),
    ("C-str", "722.2", "70.5", "68.11", "15.33", "137.8"),
    ("A'", "531.1", "25.4", "71.50", "11.48", "103.2"),
    ("B'", "555.8", "31.2", "71.50", "12.09", "108.6"),
    ("C'", "633.8", "49.6", "72.50", "14.22", "127.8"),
    ("C1'", "633.8", "49.6", "71.50", "14.00", "125.9"),
    ("C'-low", "633.8", "49.6", "73.34", "14.40", "129.4"),
    ("C'-cost", "633.8", "49.6", "71.15", "13.93", "125.2"),
    ("C'-str", "633.8", "49.6", "67.32", "13.09", "117.7"),
]


@pytest.mark.parametrize("tag,rev,growth,gm,eps,px", V8_MAIN_TABLE)
def test_scenarios_match_v8_output(nv, tag, rev, growth, gm, eps, px):
    p = nv.scenarios()[tag]
    m = implied.nvda_multiple(nv.ds)
    assert (f1(p.rev), f"{p.growth * 100:.1f}", f"{p.gm * 100:.2f}", f2(p.eps), f1(m.implied(p.eps))) == (rev, growth, gm, eps, px)


def test_port_reproduces_model_v41_base(nv):
    a = nv.scenarios()["A"]
    assert a.eps == pytest.approx(nv.model_eps_a, abs=1e-4)       # 12.9673，只按出货量
    assert nv.s_nv == pytest.approx(6.7847, abs=1e-4)
    b300, rubin = nv.mix_b
    assert (f"{b300:.3f}", f"{rubin:.3f}") == ("2.914", "2.910")


def test_unit_cost_build(nv):
    b = nv.unit_cost("B300", nv.asp_b300, "center")
    r2 = nv.unit_cost("Rubin", nv.asp_rubin_center, "center")
    r244 = nv.unit_cost("Rubin", nv.asp_rubin, "center")
    assert (f"{b.base:.3f}", f"{b.delta:.3f}", f"{b.pct:.3f}") == ("16.983", "2.251", "0.133")
    assert (f"{r2.base:.3f}", f"{r2.delta:.3f}", f"{r2.pct:.3f}") == ("33.965", "6.143", "0.181")
    assert (f"{r244.base:.3f}", f"{r244.delta:.3f}", f"{r244.pct:.3f}") == ("41.493", "6.200", "0.149")
    hbm4 = next(row for row in r2.rows if row.category == "hbm4")
    assert f"{hbm4.base * hbm4.inc:.3f}" == "3.460"
    cc = nv.costed(CENTER, "center")
    assert (f1(cc.d_cogs), f1(cc.d_rev), f"{cc.cost_take:.2f}") == ("24.4", "78.1", "0.31")


def test_hbm4_center_70_and_low_end_46_are_not_mixed(nv):
    ds = nv.ds
    center, low = ds.input("cost.increase.hbm4_center"), ds.input("cost.increase.hbm4_low")
    assert (center.value, center.status) == (0.70, "verified")   # TrendForce 8 月合约价区间低端，作中性
    assert (low.value, low.status) == (0.46, "derived")          # 外部估计最低端，3.00 ÷ 2.05 − 1
    rows = {case: next(r for r in nv.unit_cost("Rubin", nv.asp_rubin_center, case).rows if r.category == "hbm4")
            for case in ("low", "center")}
    assert rows["center"].inc == 0.70 and rows["low"].inc == 0.46
    rc = nv.guide_reconciliation(CENTER)
    assert rc.hbm4_low_end == 0.46 and rc.hbm4_allowed < rc.hbm4_low_end < center.value


def test_guide_reconciliation(nv):
    r2, r1 = nv.guide_reconciliation("C'-cost"), nv.guide_reconciliation("C-cost")
    assert (f"{r2.price_needed * 100:.1f}", f2(r2.at_price.eps), f"{r2.hbm4_allowed * 100:.1f}") == ("21.0", "14.99", "18.4")
    assert (f"{r1.price_needed * 100:.1f}", f2(r1.at_price.eps), f"{r1.hbm4_allowed * 100:.1f}") == ("18.8", "16.99", "32.0")
    assert f"{nv.guide_unit_cost_rise * 100:.1f}" == "11.0"
    assert f"{r2.guide_cost_take * 100:.0f}" == "20"


def test_outlook_and_supply(nv):
    ot = nv.outlook_test()
    assert f"{ot['uplift'] * 100:.1f}" == "26.9"
    assert f"{ot['panels'][1]['price_needed_b_mix'] * 100:.1f}" == "18.2"
    assert f"{ot['panels'][1]['rubin_share_needed'] * 100:.1f}" == "55.1"
    assert f"{ot['panels'][2]['price_needed_b_mix'] * 100:.1f}" == "35.7"
    assert ot["panels"][2]["rubin_share_needed"] is None
    assert f"{ot['panels'][2]['price_needed_all_rubin'] * 100:.1f}" == "16.2"
    sp = nv.supply()
    assert sp["binding"] == "ABF 载板"
    # 三个百分比各指什么：全行业载板供需比、英伟达出货占计划、只按出货量的收入增速
    assert f"{sp['ratios']['ABF 载板'] * 100:.1f}" == "75.8"
    assert f"{sp['nvda_ship_share'] * 100:.1f}" == "78.8"
    assert f"{nv.scenarios()['A'].growth * 100:.1f}" == "39.7"
    assert (f"{sp['cowos_ratio_ctee']:.2f}", f"{sp['cowos_ratio_goldman']:.2f}") == ("1.31", "1.45")
    assert (f"{sp['substrate_growth_2027'] * 100:.1f}", f"{sp['substrate_gap'] * 100:.1f}") == ("17.8", "32.0")
    rec = nv.recovery()
    assert (f"{rec[2]['recovered']:.0%}", f"{rec[1]['recovered']:.0%}") == ("49%", "87%")


def test_quarterly_path_and_february_thresholds(nv):
    qp = nv.quarterly_path()
    assert {k: f"{g * 100:.1f}" for k, (_, g) in qp["paths"].items()} == {"75% 计划": "17.9", "C": "16.8", "C'": "11.2", "A": "8.3"}
    t = nv.thresholds()
    assert (t["q1_confirm"], t["q1_falsify"]) == (134.2, 141.0)   # 1,342 亿确认空方，1,410 亿证伪


@pytest.mark.parametrize("q1,lo,hi,confirmed,falsified", [
    (130.0, 0.72, 0.73, True, False),
    (134.2, 0.71, 0.72, True, False),
    (138.0, 0.72, 0.73, False, False),
    (141.5, 0.72, 0.73, False, True),     # 毛利率守住 72%–73% 且第一季度指引超过 1,410 亿：看空不成立
    (141.5, 0.70, 0.71, False, False),    # 收入到了但毛利率没守住：不算证伪
])
def test_february_check(nv, q1, lo, hi, confirmed, falsified):
    r = nv.february_check(q1_rev_guide=q1, gm_guide_low=lo, gm_guide_high=hi)
    assert (r.bear_confirmed, r.bear_falsified) == (confirmed, falsified)
    assert r.readings


def test_center_depends_on_listed_unverified_inputs(nv):
    keys = nv.inputs_for(lambda: nv.costed(CENTER, "center"))
    unv = {i.key for i in nv.ds.with_status("unverified", keys)}
    assert {"base.compute_frac", "base.sub_idx_rubin", "cost.increase.hbm3e_center", "cost.b300.substrate_k"} <= unv
    assert not any(k.startswith("market.") for k in keys)                       # 经营演算不读股价
    assert not {"cost.increase.hbm4_low", "cost.increase.hbm4_stress"} & keys    # 中心不读低、压力值


# ---------------------------------------------------------------- 美光、闪迪

def test_memory_base_bear_bull(memds):
    res = mem.run_all(memds)
    mu, sn = res["base"].mu, res["base"].sndk
    assert (f2(mu.eps_cy27), f2(mu.eps_fy27), f2(mu.consensus_cy27)) == ("180.58", "171.50", "185.05")
    assert f"{mu.vs_consensus_cy27 * 100:.1f}" == "-2.4"
    assert (f2(res["bear"].mu.eps_cy27), f2(res["bull"].mu.eps_cy27)) == ("146.59", "198.16")
    assert (f2(mu.quarters["FQ1-27"].eps), f2(mu.quarters["FQ2-27"].eps)) == ("38.20", "42.31")
    assert f"{mu.hbm_cy27 / mu.rev_cy27 * 100:.1f}" == "9.6"
    assert f"{res['base'].hbm['utilisation'] * 100:.1f}" == "95.3"
    assert (f2(sn.eps_cy27), f2(sn.eps_fy27), f2(sn.consensus_cy27)) == ("28.19", "27.74", "32.13")
    assert f"{sn.vs_consensus_cy27 * 100:.1f}" == "-12.3"
    assert f2(res["bear"].sndk.eps_cy27) == "24.51"


def test_mu_normalized_eps_brackets_report_value(memds):
    mu = mem.run(memds).mu
    lo, hi = mu.normalized_eps(0.452, other_income=False), mu.normalized_eps(0.452)
    assert (f2(lo), f2(hi)) == ("52.56", "54.63")      # 03 核对表 F3
    assert lo < memds["mu.facts.normalized_eps_report"] < hi


def test_memory_implied_multiples(memds):
    res = mem.run_all(memds)
    mm = implied.memory_multiples(memds, res["base"])
    assert (f"{mm['MU'].value:.4f}", f1(mm["MU"].implied(res["base"].mu.eps_cy27)), f1(mm["MU"].implied(res["bear"].mu.eps_cy27))) \
        == ("3.2491", "586.7", "476.3")
    assert (f"{mm['SNDK'].value:.4f}", f1(mm["SNDK"].implied(res["base"].sndk.eps_cy27))) == ("2.2910", "64.6")


def test_december_check_directions(memds):
    res = mem.run(memds)
    lines = mem.december_check(memds, res, fq1_eps=37.0, fq1_gm=0.87, inventory_days=150, fq2_eps_guide=43.0)
    assert "低于指引" in lines[0] and "守住" in lines[1] and "积压" in lines[2] and "往后推" in lines[3]


# ---------------------------------------------------------------- AMD：定价输入未核验

def test_amd_pricing_inputs_marked_unverified():
    a = I.load("amd")
    assert a.meta["placeholder"] is True
    for k in amd.PRICING_KEYS:
        i = a.input(k)
        assert i.status == "unverified" and i.is_placeholder, k
    assert len(amd.missing_inputs(a)) == 3
    assert a.input("known.mi455x_hbm_gb").status == "unverified"   # 只有搜索摘要
    with pytest.raises(I.UnverifiedInputError):
        amd.price_mix_cost_eps(a)
