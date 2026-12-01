"""把 SEC companyfacts（XBRL）整理成标准化的年度三张表。

规则：
- 美国公司只用 10-K / 10-K/A 里的数据；外国公司（20-F）用 20-F 里的数据，
  会计准则（US GAAP 或 IFRS）和报告货币按公司自动识别，见 detect_basis。
- 期间类科目（利润表、现金流量表）只取长度约一年的期间（340–390 天）。
- 时点类科目（资产负债表）只取落在财年末日期上的值。
- 同一期间有多次披露时，取最晚提交的值（即重述后的口径）。
- 单位标错：同一期末第一次和最晚提交的值正好差 10 的整数次幂（≥100 倍，误差 1% 内）时，
  其中一次提交把单位标错了。哪一次标错，看同一标签前后两年的数量级，取量级一致的那一组，
  并在 provenance 里写明。见 _annual_series。
- 每个标准科目按优先级尝试多组 XBRL 标签；每年分别选第一组有数据的。
  一组里有多个标签时相加；标签前加 "-" 表示减去。
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT"}
FOREIGN_ANNUAL_FORMS = {"20-F", "20-F/A"}
MIN_DAYS, MAX_DAYS = 340, 390


@dataclass(frozen=True)
class Basis:
    """从 companyfacts 里取数的口径：会计准则分类标准、货币、年报表格。"""

    taxonomy: str = "us-gaap"
    unit: str = "USD"
    forms: frozenset[str] = frozenset(ANNUAL_FORMS)


US_BASIS = Basis()

# 每个标准科目：(是否时点类, [备选标签组...])
Alt = tuple[str, ...]
CONCEPTS: dict[str, tuple[bool, list[Alt]]] = {
    # ---- 利润表 ----
    "revenue": (False, [
        ("RevenueFromContractWithCustomerExcludingAssessedTax",),
        ("Revenues",),
        ("SalesRevenueNet",),
        ("RevenueFromContractWithCustomerIncludingAssessedTax",),
        ("SalesRevenueGoodsNet",),
    ]),
    "cogs": (False, [
        ("CostOfGoodsAndServicesSold",),
        ("CostOfRevenue",),
        ("CostOfGoodsSold",),
        ("CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",),
        ("CostOfServices",),
    ]),
    "gross_profit": (False, [("GrossProfit",)]),
    "sga": (False, [
        ("SellingGeneralAndAdministrativeExpense",),
        ("GeneralAndAdministrativeExpense", "SellingAndMarketingExpense"),
    ]),
    "rnd": (False, [
        ("ResearchAndDevelopmentExpense",),
        ("ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",),
    ]),
    "operating_income": (False, [("OperatingIncomeLoss",)]),
    "interest_expense": (False, [
        ("InterestExpense",),
        ("InterestExpenseNonoperating",),
        ("InterestExpenseDebt",),
        ("InterestAndDebtExpense",),
    ]),
    "interest_income": (False, [
        ("InvestmentIncomeInterest",),
        ("InvestmentIncomeInterestAndDividend",),
        ("InterestIncomeOther",),
    ]),
    "pretax_income": (False, [
        ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",),
        ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",),
    ]),
    "income_tax": (False, [("IncomeTaxExpenseBenefit",)]),
    "net_income": (False, [
        ("NetIncomeLoss",),
        ("NetIncomeLossAvailableToCommonStockholdersBasic",),
        ("ProfitLoss",),
    ]),
    "da": (False, [
        ("DepreciationDepletionAndAmortization",),
        ("DepreciationAmortizationAndAccretionNet",),
        ("DepreciationAndAmortization",),
        ("Depreciation",),
    ]),
    # ---- 现金流量表 ----
    "cfo": (False, [
        ("NetCashProvidedByUsedInOperatingActivities",),
        ("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",),
    ]),
    "capex": (False, [
        ("PaymentsToAcquirePropertyPlantAndEquipment",),
        ("PaymentsToAcquireProductiveAssets",),
    ]),
    "sbc": (False, [("ShareBasedCompensation",), ("AllocatedShareBasedCompensationExpense",)]),
    "dividends": (False, [("PaymentsOfDividends",), ("PaymentsOfDividendsCommonStock",)]),
    "buybacks": (False, [("PaymentsForRepurchaseOfCommonStock",)]),
    # ---- 资产负债表 ----
    "cash": (True, [
        ("CashAndCashEquivalentsAtCarryingValue",),
        ("CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",),
        ("Cash",),
    ]),
    "st_investments": (True, [
        ("ShortTermInvestments",),
        ("MarketableSecuritiesCurrent",),
        ("AvailableForSaleSecuritiesCurrent",),
        ("AvailableForSaleSecuritiesDebtSecuritiesCurrent",),
    ]),
    "lt_investments": (True, [
        ("MarketableSecuritiesNoncurrent",),
        ("AvailableForSaleSecuritiesNoncurrent",),
        ("AvailableForSaleSecuritiesDebtSecuritiesNoncurrent",),
        ("LongTermInvestments",),
    ]),
    "receivables": (True, [("AccountsReceivableNetCurrent",), ("ReceivablesNetCurrent",)]),
    "inventory": (True, [("InventoryNet",)]),
    "current_assets": (True, [("AssetsCurrent",)]),
    "ppe": (True, [("PropertyPlantAndEquipmentNet",)]),
    "total_assets": (True, [("Assets",)]),
    "accounts_payable": (True, [
        ("AccountsPayableCurrent",),
        ("AccountsPayableAndAccruedLiabilitiesCurrent",),
    ]),
    "current_liabilities": (True, [("LiabilitiesCurrent",)]),
    "debt_current": (True, [
        ("DebtCurrent",),
        ("LongTermDebtCurrent", "ShortTermBorrowings", "CommercialPaper"),
        ("LongTermDebtAndCapitalLeaseObligationsCurrent", "ShortTermBorrowings", "CommercialPaper"),
        ("ShortTermBorrowings", "CommercialPaper"),
    ]),
    "debt_noncurrent": (True, [
        ("LongTermDebtNoncurrent",),
        ("LongTermDebtAndCapitalLeaseObligations",),
        ("LongTermDebt", "-LongTermDebtCurrent"),
    ]),
    "total_liabilities": (True, [("Liabilities",)]),
    "equity": (True, [
        ("StockholdersEquity",),
        ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "-MinorityInterest"),
    ]),
    "minority_interest": (True, [("MinorityInterest",)]),
    "retained_earnings": (True, [("RetainedEarningsAccumulatedDeficit",)]),
    "liabilities_and_equity": (True, [("LiabilitiesAndStockholdersEquity",)]),
}

# IFRS 公司（台积电、联电、日月光、格芯等 20-F 公司）。键和 CONCEPTS 一致。
IFRS_CONCEPTS: dict[str, tuple[bool, list[Alt]]] = {
    "revenue": (False, [("Revenue",), ("RevenueFromContractsWithCustomers",)]),
    "cogs": (False, [("CostOfSales",)]),
    "gross_profit": (False, [("GrossProfit",)]),
    "sga": (False, [("SellingGeneralAndAdministrativeExpense",),
                    ("GeneralAndAdministrativeExpense", "SellingExpense")]),
    "rnd": (False, [("ResearchAndDevelopmentExpense",)]),
    "operating_income": (False, [("ProfitLossFromOperatingActivities",)]),
    "interest_expense": (False, [("InterestExpense",), ("FinanceCosts",)]),
    "interest_income": (False, [("InterestRevenueCalculatedUsingEffectiveInterestMethod",),
                                ("FinanceIncome",)]),
    "pretax_income": (False, [("ProfitLossBeforeTax",)]),
    "income_tax": (False, [("IncomeTaxExpenseContinuingOperations",)]),
    "net_income": (False, [("ProfitLossAttributableToOwnersOfParent",), ("ProfitLoss",)]),
    "da": (False, [("DepreciationAndAmortisationExpense",),
                   ("AdjustmentsForDepreciationAndAmortisationExpense",),
                   ("DepreciationExpense",)]),
    "cfo": (False, [("CashFlowsFromUsedInOperatingActivities",)]),
    "capex": (False, [("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",)]),
    "sbc": (False, [("AdjustmentsForSharebasedPayments",)]),
    "dividends": (False, [("DividendsPaidClassifiedAsFinancingActivities",)]),
    "buybacks": (False, [("PaymentsToAcquireOrRedeemEntitysShares",)]),
    "cash": (True, [("CashAndCashEquivalents",)]),
    "st_investments": (True, [
        ("CurrentFinancialAssetsAtAmortisedCost", "CurrentFinancialAssetsAtFairValueThroughProfitOrLoss",
         "CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome"),
        ("CurrentFinancialAssetsAtFairValueThroughProfitOrLoss",
         "CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome"),
        ("CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome",),
    ]),
    "lt_investments": (True, [
        ("NoncurrentFinancialAssetsAtAmortisedCost",
         "NoncurrentFinancialAssetsAtFairValueThroughProfitOrLoss",
         "NoncurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome"),
        ("NoncurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome",),
    ]),
    "receivables": (True, [("CurrentTradeReceivables",), ("TradeAndOtherCurrentReceivables",)]),
    "inventory": (True, [("Inventories",)]),
    "current_assets": (True, [("CurrentAssets",)]),
    "ppe": (True, [("PropertyPlantAndEquipment",)]),
    "total_assets": (True, [("Assets",)]),
    "accounts_payable": (True, [("TradeAndOtherCurrentPayablesToTradeSuppliers",),
                                ("CurrentTradePayables",), ("TradeAndOtherCurrentPayables",)]),
    "current_liabilities": (True, [("CurrentLiabilities",)]),
    "debt_current": (True, [
        ("ShorttermBorrowings", "CurrentPortionOfLongtermBorrowings",
         "CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued"),
        ("CurrentBondsIssuedAndCurrentPortionOfNoncurrentBondsIssued", "CurrentPortionOfLongtermBorrowings"),
        ("CurrentPortionOfLongtermBorrowings",),
        ("ShorttermBorrowings",),
    ]),
    "debt_noncurrent": (True, [
        ("NoncurrentPortionOfNoncurrentBondsIssued", "LongtermBorrowings"),
        ("LongtermBorrowings",),
        ("NoncurrentPortionOfNoncurrentLoansReceived",),
    ]),
    "total_liabilities": (True, [("Liabilities",)]),
    "equity": (True, [("EquityAttributableToOwnersOfParent",)]),
    "minority_interest": (True, [("NoncontrollingInterests",)]),
    "retained_earnings": (True, [("RetainedEarnings",)]),
    "liabilities_and_equity": (True, [("EquityAndLiabilities",)]),
}
assert IFRS_CONCEPTS.keys() == CONCEPTS.keys()


def detect_basis(facts: dict) -> Basis:
    """按公司实际披露选择口径。

    有 10-K 美元收入数据的，用 US GAAP + 美元 + 10-K（美国公司）；
    否则看 20-F：优先 US GAAP，没有再用 IFRS；货币取 20-F 里收入数据最多的那种
    （台积电的 20-F 同时有新台币原值和少量美元折算值，应取新台币）。
    """
    f = facts.get("facts", {})
    revenue_tags = {"us-gaap": [a[0] for a in CONCEPTS["revenue"][1]],
                    "ifrs-full": [a[0] for a in IFRS_CONCEPTS["revenue"][1]]}

    def unit_counts(tax: str, forms: set[str]) -> dict[str, int]:
        counts: dict[str, int] = {}
        for tag in revenue_tags[tax]:
            for unit, xs in f.get(tax, {}).get(tag, {}).get("units", {}).items():
                counts[unit] = counts.get(unit, 0) + sum(x.get("form") in forms for x in xs)
        return {u: n for u, n in counts.items() if n}

    if unit_counts("us-gaap", ANNUAL_FORMS).get("USD"):
        return US_BASIS
    for tax in ("us-gaap", "ifrs-full"):
        counts = unit_counts(tax, FOREIGN_ANNUAL_FORMS)
        if counts:
            return Basis(tax, max(counts, key=counts.get), frozenset(FOREIGN_ANNUAL_FORMS))
    return US_BASIS


# 总额类科目：有的公司会用优先级更高的标签披露一个很小的附注项目，
# 所以在所有备选标签里取当年绝对值最大的那个。
PICK_LARGEST = {"revenue", "cogs"}


@dataclass
class Statements:
    """年度标准化报表。table 的行是财年，列是标准科目，单位美元。"""

    entity: str
    cik: int
    table: pd.DataFrame
    fiscal_year_end: dict[int, date]
    provenance: dict[str, dict[int, str]] = field(default_factory=dict)
    basis: Basis = US_BASIS
    # 每个财年的年度数字第一次出现在年报里的提交日期（即这一年年报的提交日），用于按披露时间截断
    filed: dict[int, date] = field(default_factory=dict)

    @property
    def currency(self) -> str:
        return self.basis.unit

    def tags_used(self, item: str) -> list[str]:
        return sorted(set(self.provenance.get(item, {}).values()))


def _fiscal_year(end: date) -> int:
    # 与 Compustat 惯例一致：财年在 1–5 月结束的，算作上一年。
    return end.year - 1 if end.month <= 5 else end.year


UNIT_MIN_POWER = 2       # 相差 10^2 = 100 倍以上才算单位问题
UNIT_TOLERANCE = 0.01    # 比值和 10^k 的相对误差上限（容纳四舍五入和小幅重述）
NEIGHBOR_DAYS = 800      # 参照期：前后约两年


def _unit_gap(a: float, b: float) -> int:
    """a 正好是 b 的 10^k 倍（|k| ≥ 2，同号，误差 1% 内）时返回 k，否则返回 0。"""
    if a == 0 or b == 0 or (a > 0) != (b > 0):
        return 0
    r = a / b
    k = round(math.log10(r))
    return k if abs(k) >= UNIT_MIN_POWER and abs(r / 10 ** k - 1) < UNIT_TOLERANCE else 0


def _annual_series(facts: dict, tag: str, instant: bool, basis: Basis = US_BASIS,
                   vintage: str = "latest") -> tuple[dict[date, float], dict[date, str]]:
    """返回 ({期末日期: 值}, {期末日期: 单位修正说明})。

    同一期末被多次提交时：vintage="latest" 取最晚提交的（含之后年报里的重述）；
    "first" 取第一次提交的（当时实际能看到的数）。

    单位标错：第一次和最晚提交的值正好差 10^k 倍（|k| ≥ 2）时，说明其中一次提交把单位标错了
    （例如把以千元为单位的数当成元，或反过来）。按数据看，两个方向都常见：后来的年报标错
    （CIK 1036044 2021 年净利润 1.62e6 → 1.62e12），第一次的年报标错、后来改对的更多
    （常见是小了 1000 倍）。所以不能固定取某一次，而是和同一标签前后两年所有提交值的中位数
    比数量级：一组离中位数比另一组近至少 10 倍，就用这一组（组内仍按 vintage 取最晚或第一次）；
    分不出来，或没有前后年份可比，就不改。
    """
    node = facts.get("facts", {}).get(basis.taxonomy, {}).get(tag)
    if not node or basis.unit not in node.get("units", {}):
        return {}, {}
    by_end: dict[date, list[tuple[str, float]]] = {}
    for x in node["units"][basis.unit]:
        if x.get("form") not in basis.forms:
            continue
        end = date.fromisoformat(x["end"])
        if not instant:
            if "start" not in x:
                continue
            days = (end - date.fromisoformat(x["start"])).days
            if not MIN_DAYS <= days <= MAX_DAYS:
                continue
        elif "start" in x:
            continue
        by_end.setdefault(end, []).append((x.get("filed", ""), float(x["val"])))

    def latest_of(xs: list[tuple[str, float]]) -> tuple[str, float]:
        return next(fv for fv in xs if fv[0] == xs[-1][0])   # 同一天提交的多条，取先出现的

    values: dict[date, float] = {}
    notes: dict[date, str] = {}
    for end, xs in by_end.items():
        xs.sort(key=lambda fv: fv[0])   # 按提交日期；同一天的保持原顺序
        first, latest = xs[0], latest_of(xs)
        pick = latest if vintage == "latest" else first
        k = _unit_gap(latest[1], first[1])
        if k:
            ref = [abs(v) for e, ys in by_end.items()
                   if e != end and abs((e - end).days) <= NEIGHBOR_DAYS for _, v in ys if v != 0]
            if ref:
                mid = statistics.median(ref)
                d_first = abs(math.log10(abs(first[1]) / mid))
                d_latest = abs(math.log10(abs(latest[1]) / mid))
                good = first if d_first + 1 <= d_latest else latest if d_latest + 1 <= d_first else None
                if good is not None:
                    group = [fv for fv in xs if fv[1] != 0 and 0.1 < fv[1] / good[1] < 10]
                    chosen = latest_of(group) if vintage == "latest" else group[0]
                    if chosen is not pick:
                        power = round(math.log10(abs(pick[1] / chosen[1])))
                        notes[end] = (f"单位修正：{pick[0]} 提交的 {pick[1]:.6g} 是同期其他提交的 "
                                      f"10^{power} 倍，和前后两年量级不符，改用 {chosen[0]} 提交的 {chosen[1]:.6g}")
                        pick = chosen
        values[end] = pick[1]
    return values, notes


def _annual_facts(facts: dict, tag: str, instant: bool, basis: Basis = US_BASIS,
                  vintage: str = "latest") -> dict[date, float]:
    """返回 {期末日期: 值}，规则见 _annual_series。"""
    return _annual_series(facts, tag, instant, basis, vintage)[0]


def _first_filed(facts: dict, fy_ends: dict[int, date], concepts=CONCEPTS,
                 basis: Basis = US_BASIS) -> dict[int, date]:
    """每个财年的年度收入、净利润、经营现金流第一次被提交的日期。"""
    out: dict[int, date] = {}
    for item in ("revenue", "net_income", "cfo"):
        for alt in concepts[item][1]:
            node = facts.get("facts", {}).get(basis.taxonomy, {}).get(alt[0].lstrip("-"))
            if not node or basis.unit not in node.get("units", {}):
                continue
            for x in node["units"][basis.unit]:
                if x.get("form") not in basis.forms or "start" not in x or not x.get("filed"):
                    continue
                end = date.fromisoformat(x["end"])
                if not MIN_DAYS <= (end - date.fromisoformat(x["start"])).days <= MAX_DAYS:
                    continue
                for fy, fy_end in fy_ends.items():
                    if abs((end - fy_end).days) <= 7:
                        d = date.fromisoformat(x["filed"])
                        if fy not in out or d < out[fy]:
                            out[fy] = d
    return out


def _fiscal_year_ends(facts: dict, concepts=CONCEPTS, basis: Basis = US_BASIS) -> dict[int, date]:
    """用收入、净利润等年度期间的期末日期确定每个财年的结束日。"""
    ends: dict[int, date] = {}
    for item in ("revenue", "net_income", "cfo"):
        for alt in concepts[item][1]:
            for d in _annual_facts(facts, alt[0], instant=False, basis=basis):
                fy = _fiscal_year(d)
                if fy not in ends or d > ends[fy]:
                    ends[fy] = d
    return dict(sorted(ends.items()))


def _match_key(values: dict[date, float], fy_end: date) -> date | None:
    """离财年末最近、且相差不超过 7 天的期末日期（52/53 周财年日期会差几天）。"""
    if fy_end in values:
        return fy_end
    near = [(abs((d - fy_end).days), d) for d in values if abs((d - fy_end).days) <= 7]
    return min(near)[1] if near else None


def _match_date(values: dict[date, float], fy_end: date) -> float | None:
    key = _match_key(values, fy_end)
    return None if key is None else values[key]


def build_statements(facts: dict, basis: Basis | None = None, vintage: str = "latest") -> Statements:
    """vintage="latest"：每个数取最晚提交的口径（默认，含重述）；"first"：取第一次披露的口径。"""
    basis = basis or detect_basis(facts)
    concepts = IFRS_CONCEPTS if basis.taxonomy == "ifrs-full" else CONCEPTS
    fy_ends = _fiscal_year_ends(facts, concepts, basis)
    rows: dict[int, dict[str, float]] = {fy: {} for fy in fy_ends}
    provenance: dict[str, dict[int, str]] = {}
    cache: dict[tuple[str, bool], tuple[dict[date, float], dict[date, str]]] = {}

    def series(tag: str, instant: bool) -> tuple[dict[date, float], dict[date, str]]:
        key = (tag, instant)
        if key not in cache:
            cache[key] = _annual_series(facts, tag, instant, basis, vintage)
        return cache[key]

    def lookup(tag: str, instant: bool, fy_end: date) -> tuple[float | None, str | None]:
        values, notes = series(tag, instant)
        key = _match_key(values, fy_end)
        return (None, None) if key is None else (values[key], notes.get(key))

    def value_of(alt: Alt, instant: bool, fy_end: date) -> tuple[float, list[str]] | None:
        if lookup(alt[0].lstrip("-"), instant, fy_end)[0] is None:
            return None
        total, notes = 0.0, []
        for tag in alt:
            v, note = lookup(tag.lstrip("-"), instant, fy_end)
            if v is not None:
                total += -v if tag.startswith("-") else v
            if note:
                notes.append(f"{tag.lstrip('-')} {note}")
        return total, notes

    for item, (instant, alts) in concepts.items():
        for fy, fy_end in fy_ends.items():
            found = [(alt, r) for alt in alts if (r := value_of(alt, instant, fy_end)) is not None]
            if not found:
                continue
            if item in PICK_LARGEST:
                alt, (v, notes) = max(found, key=lambda ar: abs(ar[1][0]))
            else:
                alt, (v, notes) = found[0]
            rows[fy][item] = v
            provenance.setdefault(item, {})[fy] = "+".join(alt) + "".join(f"（{n}）" for n in notes)

    table = pd.DataFrame.from_dict(rows, orient="index").reindex(columns=list(CONCEPTS))
    table.index.name = "fiscal_year"
    _derive(table, provenance)
    return Statements(
        entity=facts.get("entityName", ""),
        cik=int(facts.get("cik", 0)),
        table=table,
        fiscal_year_end=fy_ends,
        provenance=provenance,
        basis=basis,
        filed=_first_filed(facts, fy_ends, concepts, basis),
    )


def _derive(t: pd.DataFrame, prov: dict[str, dict[int, str]]) -> None:
    """用会计恒等式补齐缺失科目，并在 provenance 里标明是推算的。"""

    def fill(item: str, values: pd.Series, how: str) -> None:
        mask = t[item].isna() & values.notna()
        t.loc[mask, item] = values[mask]
        for fy in t.index[mask]:
            prov.setdefault(item, {})[int(fy)] = f"推算: {how}"

    fill("gross_profit", t["revenue"] - t["cogs"], "revenue - cogs")
    fill("cogs", t["revenue"] - t["gross_profit"], "revenue - gross_profit")
    mi = t["minority_interest"].fillna(0)
    fill("total_liabilities", t["liabilities_and_equity"] - t["equity"] - mi,
         "liabilities_and_equity - equity - minority_interest")
    fill("total_liabilities", t["total_assets"] - t["equity"] - mi,
         "total_assets - equity - minority_interest")
    for item in ("debt_current", "debt_noncurrent", "st_investments", "lt_investments", "minority_interest"):
        # 这些科目没披露通常表示为零，不是缺数据。
        mask = t[item].isna() & t["total_assets"].notna()
        t.loc[mask, item] = 0.0
        for fy in t.index[mask]:
            prov.setdefault(item, {})[int(fy)] = "未披露，按 0 处理"
