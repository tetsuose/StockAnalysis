"""把 SEC companyfacts（XBRL）整理成标准化的年度三张表。

规则：
- 只用 10-K / 10-K/A 里的数据。
- 期间类科目（利润表、现金流量表）只取长度约一年的期间（340–390 天）。
- 时点类科目（资产负债表）只取落在财年末日期上的值。
- 同一期间有多次披露时，取最晚提交的值（即重述后的口径）。
- 每个标准科目按优先级尝试多组 XBRL 标签；每年分别选第一组有数据的。
  一组里有多个标签时相加；标签前加 "-" 表示减去。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import pandas as pd

ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT"}
MIN_DAYS, MAX_DAYS = 340, 390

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

    def tags_used(self, item: str) -> list[str]:
        return sorted(set(self.provenance.get(item, {}).values()))


def _fiscal_year(end: date) -> int:
    # 与 Compustat 惯例一致：财年在 1–5 月结束的，算作上一年。
    return end.year - 1 if end.month <= 5 else end.year


def _annual_facts(facts: dict, tag: str, instant: bool) -> dict[date, float]:
    """返回 {期末日期: 值}，同一期末取最晚提交的。"""
    node = facts.get("facts", {}).get("us-gaap", {}).get(tag)
    if not node or "USD" not in node.get("units", {}):
        return {}
    best: dict[date, tuple[str, float]] = {}
    for x in node["units"]["USD"]:
        if x.get("form") not in ANNUAL_FORMS:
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
        filed = x.get("filed", "")
        if end not in best or filed > best[end][0]:
            best[end] = (filed, float(x["val"]))
    return {k: v for k, (_, v) in best.items()}


def _fiscal_year_ends(facts: dict) -> dict[int, date]:
    """用收入、净利润等年度期间的期末日期确定每个财年的结束日。"""
    ends: dict[int, date] = {}
    for item in ("revenue", "net_income", "cfo"):
        for alt in CONCEPTS[item][1]:
            for d in _annual_facts(facts, alt[0], instant=False):
                fy = _fiscal_year(d)
                if fy not in ends or d > ends[fy]:
                    ends[fy] = d
    return dict(sorted(ends.items()))


def _match_date(values: dict[date, float], fy_end: date) -> float | None:
    """取离财年末最近、且相差不超过 7 天的值（52/53 周财年日期会差几天）。"""
    if fy_end in values:
        return values[fy_end]
    near = [(abs((d - fy_end).days), v) for d, v in values.items() if abs((d - fy_end).days) <= 7]
    return min(near)[1] if near else None


def build_statements(facts: dict) -> Statements:
    fy_ends = _fiscal_year_ends(facts)
    rows: dict[int, dict[str, float]] = {fy: {} for fy in fy_ends}
    provenance: dict[str, dict[int, str]] = {}
    cache: dict[tuple[str, bool], dict[date, float]] = {}

    def series(tag: str, instant: bool) -> dict[date, float]:
        key = (tag, instant)
        if key not in cache:
            cache[key] = _annual_facts(facts, tag, instant)
        return cache[key]

    def lookup(tag: str, instant: bool, fy_end: date) -> float | None:
        return _match_date(series(tag, instant), fy_end)

    def value_of(alt: Alt, instant: bool, fy_end: date) -> float | None:
        if lookup(alt[0].lstrip("-"), instant, fy_end) is None:
            return None
        total = 0.0
        for tag in alt:
            v = lookup(tag.lstrip("-"), instant, fy_end)
            if v is not None:
                total += -v if tag.startswith("-") else v
        return total

    for item, (instant, alts) in CONCEPTS.items():
        for fy, fy_end in fy_ends.items():
            found = [(alt, v) for alt in alts if (v := value_of(alt, instant, fy_end)) is not None]
            if not found:
                continue
            if item in PICK_LARGEST:
                alt, v = max(found, key=lambda av: abs(av[1]))
            else:
                alt, v = found[0]
            rows[fy][item] = v
            provenance.setdefault(item, {})[fy] = "+".join(alt)

    table = pd.DataFrame.from_dict(rows, orient="index").reindex(columns=list(CONCEPTS))
    table.index.name = "fiscal_year"
    _derive(table, provenance)
    return Statements(
        entity=facts.get("entityName", ""),
        cik=int(facts.get("cik", 0)),
        table=table,
        fiscal_year_end=fy_ends,
        provenance=provenance,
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
