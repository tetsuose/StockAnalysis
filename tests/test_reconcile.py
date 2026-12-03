import pytest

from stockanalysis.supplychain import reconcile as rc
from stockanalysis.supplychain.reconcile_report import build, hbm_gap, ibiden_check, json_files, render_markdown


@pytest.fixture(scope="module")
def r():
    return build()


def test_every_mix_chip_has_specs():
    chips, mix = rc.load_chips(), rc.load_mix()
    missing = {c for items in mix.values() for c, _ in items if c not in chips}
    assert missing == set()


def test_historical_mix_matches_epoch_units():
    # 2024–2025 的芯片结构权重加起来应等于 Epoch 的出货颗数
    mix, units = rc.load_mix(), rc.load_units()
    for y in (2024, 2025):
        for b in rc.BUYERS + ("华为",):
            w = sum(x for _, x in mix[(y, b)])
            assert w == pytest.approx(rc.units_range(y, b, units)["mid"], abs=0.002), (y, b)


def test_content_is_weighted_spec():
    chips, mix = rc.load_chips(), rc.load_mix()
    c = rc.content(2027, "AMD", chips, mix)                         # MI455X 1.0 + MI450 0.5，良率取默认
    assert c.hbm_gb == pytest.approx((432 * 1.0 + 288 * 0.5) / 1.5 / rc.DEFAULT_YIELD)
    c = rc.content(2024, "AMD", chips, mix)                         # MI250X 不用 CoWoS
    assert c.cowos_share == pytest.approx((0.326 + 0.110) / 0.481)


def test_unit_conversions_round_trip():
    chips, mix = rc.load_chips(), rc.load_mix()
    c = rc.content(2027, "英伟达", chips, mix)
    assert rc.implied_from_hbm(rc.hbm_bottomup(7.0, c), c) == pytest.approx(7.0)
    assert rc.implied_from_cowos(rc.cowos_bottomup(7.0, c), c) == pytest.approx(7.0)
    assert rc.hbm_bottomup(1.0, c) == pytest.approx(c.hbm_gb * 8 / 1000)    # 百万颗 × GB → 十亿 Gb


def test_verdict_thresholds():
    assert rc.verdict(1.10) == "对得上" and rc.verdict(0.80) == "大致" and rc.verdict(1.5) == "对不上"
    assert rc.verdict(None) == "—"


def test_history_uses_epoch_consumption_timing(r):
    h = {(x["year"], x["tier"], x["buyer"]): x for x in r["history"]}
    nv = h[(2025, "CoWoS", "英伟达")]
    assert nv["bottomup"] == pytest.approx(377.123)                  # Epoch 按消耗
    assert nv["sales_timed"] < nv["bottomup"]                        # 爬坡期按出货更少
    tot = h[(2024, "HBM", "全行业")]
    assert tot["topdown"]["mid"] == pytest.approx(12.2)
    assert tot["ratio"] > 1.35                                       # 2024 年 HBM 对不上
    assert h[(2025, "CoWoS", "全行业")]["ratio"] < 1.35


def test_accel_share_applies_only_to_cowos(r):
    p = {(x["year"], x["buyer"]): x for x in r["packages"]}
    x = p[(2027, "英伟达")]
    chips, mix = rc.load_chips(), rc.load_mix()
    c = rc.content(2027, "英伟达", chips, mix)
    assert x["CoWoS"]["implied"]["mid"] == pytest.approx(1222 * 0.745 / c.wafers_per_pkg / 1000 / c.cowos_share)


def test_residual_is_total_minus_named(r):
    for x in r["residual"]:
        assert x["others"] == pytest.approx(x["total"] - x["named"])
        assert 0 <= x["others_share"] < 0.2


def test_gap_and_ibiden_numbers_are_consistent(r):
    g = hbm_gap(r)
    assert g["gap24"] > g["explained24_hi"] > 0
    ib = ibiden_check(r)
    assert ib["grow"][0] < ib["grow"][1] and 0 < ib["share26"] < 1


def test_report_and_json_render(r):
    md = render_markdown(r)
    for s in ("## 结论", "## 英伟达各代", "Vera 不是 GPU", "## 历史核对", "## 预测核对", "## 载板", "## 对不上的地方缺什么数据"):
        assert s in md, s
    files = json_files(r)
    assert set(files) == {"reconcile_history.json", "reconcile_packages.json", "reconcile_gens.json", "reconcile_notes.json"}
    keys = [row["key"] for row in files["reconcile_history.json"]["rows"]]
    assert len(keys) == len(set(keys))


def test_film_to_substrate_inverts_film_formula():
    one = {"low": 1.0, "mode": 1.0, "high": 1.0}
    layers = {"low": 6.0, "mode": 8.0, "high": 11.0}
    out = rc.film_to_substrate(800.0, layers, {**one, "mode": 0.7}, {**one, "mode": 0.9})
    assert out["mode"] == pytest.approx(800 * 0.7 * 0.9 / 8)
    assert out["low"] == pytest.approx(800 / 11) and out["high"] == pytest.approx(800 / 6)


def test_film_check_ai_share_is_small(r):
    f = r["film"]
    assert f["total"]["low"] < f["total"]["mode"] < f["total"]["high"]
    assert f["accel_known"][0] <= f["accel_all"][0]
    assert f["area_share"][1] < 0.10 and f["film_share"][1] < 0.10        # 远低于机构说的 26%–35%
    assert "## 用 ABF 膜面积估算载板面积" in render_markdown(r)
