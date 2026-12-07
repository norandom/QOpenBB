# Review the net-income FCF calculation

This executable example applies the method the owner confirmed and detailed on 2026-12-06. It follows the [design revision](design-annual-fcf.md) and its house line names, shortened here. All amounts are invented, in millions of one currency, and belong to no issuer. They are printed as magnitudes under each caption; supplied rows carry the statement sign (design decision 42), so capex of 30 here is a flow of -30 there. The issuer reports under IFRS 16 and has a noncontrolling shareholder.

## Calculate three historical years

The formula for each year:

- Start from consolidated profit from continuing operations, which keeps interest and the current tax expense.
- Add back depreciation and amortization of PP&E, intangible assets and right-of-use assets.
- Add back each named non-cash item: stock compensation, deferred taxes, impairments of non-current assets and goodwill, and any other item that the report names.
- Deduct the increase in operating working capital. That increase is the balance-sheet change less the named non-cash movements taken from the report.
- Deduct investment in PP&E and intangible assets, and the lease principal paid.

The method returns three figures: derived operating cash flow, FCF, and FCF after stock-compensation cost. The last is the economic view that requirement 3.6 shows beside FCF, with both labelled. The example uses three operating accounts: receivables, inventory and payables. All lines of a year come from that year's report, opening balances from its comparative column.

    >>> from decimal import Decimal as D
    >>> def owc(receivables, inventory, payables):
    ...     return receivables + inventory - payables
    >>> def annual_fcf(ni, da, noncash, opening_owc, closing_owc, adjustments, capex, lease):
    ...     increase = closing_owc - opening_owc - sum(adjustments)
    ...     ocf = ni + sum(da) + sum(noncash.values()) - increase
    ...     fcf = ocf - sum(capex) - lease
    ...     return ocf, fcf, fcf - noncash.get('stock_compensation', D(0))
    >>> years = [
    ...     dict(ni=D(50), ni_nci=D(2), da=(D(24), D(4), D(2)), noncash={'stock_compensation': D(4), 'deferred_tax': D(1)},
    ...          opening=(D(100), D(60), D(70)), closing=(D(110), D(64), D(76)), adjustments={},
    ...          capex=(D(30), D(5)), lease=D(2), stated_absent=('impairment', 'other')),
    ...     dict(ni=D(56), ni_nci=D(2), da=(D(25), D(5), D(2)),
    ...          noncash={'stock_compensation': D(5), 'deferred_tax': D(1), 'impairment': D(3)},
    ...          opening=(D(110), D(64), D(76)), closing=(D(118), D(70), D(80)),
    ...          adjustments={'acquired_working_capital': D(12)}, capex=(D(33), D(5)), lease=D(2),
    ...          stated_absent=('other',)),
    ...     dict(ni=D(60), ni_nci=D(3), da=(D(26), D(5), D(3)),
    ...          noncash={'stock_compensation': D(5), 'deferred_tax': D(1), 'loss_on_disposal_of_equipment': D(1)},
    ...          opening=(D(118), D(70), D(80)), closing=(D(125), D(72), D(85)), adjustments={},
    ...          capex=(D(35), D(5)), lease=D(3), stated_absent=('impairment',), asset_sale_proceeds=D(2)),
    ... ]
    >>> def run(year):
    ...     return annual_fcf(year['ni'], year['da'], year['noncash'], owc(*year['opening']), owc(*year['closing']),
    ...                       year['adjustments'].values(), year['capex'], year['lease'])
    >>> history = [run(year) for year in years]
    >>> history
    [(Decimal('77'), Decimal('40'), Decimal('36')), (Decimal('99'), Decimal('59'), Decimal('54')), (Decimal('97'), Decimal('54'), Decimal('49'))]

In year two the balance sheet grows by 10, of which 12 was working capital acquired with a business, so operating working capital fell by 2. The acquired 12 enters FCF as a named adjustment. Year two's impairment of non-current assets and year three's loss on disposal are named non-cash items with their own lines. None of the years has discontinued operations. Had there been any, their profit, balances and cash flows would be shown separately and left out of FCF.

Capex is gross. Year three's equipment sale brought proceeds of 2, which are shown separately and do not reduce capex.

    >>> years[2]['asset_sale_proceeds'], history[2][1]
    (Decimal('2'), Decimal('54'))

Year three's closing inventory of 72 is after a write-down of 1, whose expense is in net income. The write-down stays inside the inventory change as a named part of it. Adding it back as well would count it twice and overstate FCF by 1.

    >>> twice = dict(years[2], noncash=dict(years[2]['noncash'], inventory_write_down=D(1)))
    >>> run(twice)[1] - history[2][1]
    Decimal('1')

Net income, D&A, the opening and closing operating balances and capex are required. Stock compensation, deferred taxes, impairments, lease principal and other named items are optional. An optional line counts as zero only when the input states that the report has no such line. A line that is simply absent withholds FCF, and with it the economic view (3.6).

    >>> REQUIRED_LINES = ('ni', 'da', 'opening', 'closing', 'capex')
    >>> OPTIONAL_LINES = ('stock_compensation', 'deferred_tax', 'impairment', 'lease', 'other')
    >>> def missing_lines(year):
    ...     present = set(year) | set(year['noncash']) | set(year['stated_absent'])
    ...     if set(year['noncash']) - {'stock_compensation', 'deferred_tax', 'impairment'}:
    ...         present.add('other')
    ...     return [name for name in REQUIRED_LINES + OPTIONAL_LINES if name not in present]
    >>> [missing_lines(year) for year in years]
    [[], [], []]
    >>> missing_lines(dict(years[0], stated_absent=()))
    ['impairment', 'other']

## Validate against the annual report

Each fiscal year has one anchor file, typed from the issuer's own annual report with report and page, never copied from a provider. The example omits report and page. The required anchors are the design's minimum set:

- every supplied line, except an optional line the input states is absent;
- reported operating cash flow;
- the finance cost that the issuer adds back in its own reconciliation (IAS 7.33);
- the current tax expense and the income taxes paid;
- from the latest report, the shares outstanding used by the market value.

The file states its rounding unit, here one million. A year is validated only when every required anchor is present and every check passes or is within rounding.

Each supplied line is checked against its anchor. The comparison of derived with reported operating cash flow is the cross-statement check. The issuer adds back its finance cost every year, so that item enters every year's comparison, together with current tax expense less taxes paid. A residual up to one unit passes, and anything above half a unit for each rounded figure in the identity fails.

    >>> def tie_code(residual, figures, unit):
    ...     if abs(residual) <= unit:
    ...         return 0
    ...     return 1 if abs(residual) <= D('0.5') * figures * unit else 2
    >>> anchors = [
    ...     dict(rounding_unit=D(1), ni=D(50), ni_nci=D(2), da=(D(24), D(4), D(2)),
    ...          noncash={'stock_compensation': D(4), 'deferred_tax': D(1)}, opening=(D(100), D(60), D(70)),
    ...          closing=(D(110), D(64), D(76)), adjustments={}, capex=(D(30), D(5)), lease=D(2),
    ...          ocf=D(80), finance_cost=D(3), current_tax=D(18), tax_paid=D(18)),
    ...     dict(rounding_unit=D(1), ni=D(56), ni_nci=D(2), da=(D(25), D(5), D(2)),
    ...          noncash={'stock_compensation': D(5), 'deferred_tax': D(1), 'impairment': D(3)},
    ...          opening=(D(110), D(64), D(76)), closing=(D(118), D(70), D(80)),
    ...          adjustments={'acquired_working_capital': D(12)}, capex=(D(33), D(5)), lease=D(2),
    ...          ocf=D(102), finance_cost=D(3), current_tax=D(20), tax_paid=D(20)),
    ...     dict(rounding_unit=D(1), ni=D(60), ni_nci=D(3), da=(D(26), D(5), D(3)),
    ...          noncash={'stock_compensation': D(5), 'deferred_tax': D(1), 'loss_on_disposal_of_equipment': D(1)},
    ...          opening=(D(118), D(70), D(80)), closing=(D(125), D(72), D(85)), adjustments={},
    ...          capex=(D(35), D(5)), lease=D(3), ocf=D(99), finance_cost=D(4), current_tax=D(22), tax_paid=D(24),
    ...          shares_outstanding=D(100)),
    ... ]
    >>> LINES = ('ni', 'ni_nci', 'da', 'noncash', 'opening', 'closing', 'adjustments', 'capex', 'lease')
    >>> REQUIRED = ('rounding_unit',) + LINES + ('ocf', 'finance_cost', 'current_tax', 'tax_paid')
    >>> def items(value):
    ...     return value if isinstance(value, dict) else dict(enumerate(value)) if isinstance(value, tuple) else {0: value}
    >>> def validate(year, anchor):
    ...     missing = [key for key in REQUIRED if key not in anchor and key not in year['stated_absent']]
    ...     if missing:
    ...         return 'calculated, not validated', 'anchor missing: ' + ', '.join(missing)
    ...     unit, a = anchor['rounding_unit'], {k: items(anchor.get(k, D(0))) for k in LINES}
    ...     s = {k: items(year.get(k, D(0))) for k in LINES}
    ...     codes = [tie_code(a[k].get(i, D(0)) - s[k].get(i, D(0)), 2, unit) for k in LINES for i in set(a[k]) | set(s[k])]
    ...     bridge = anchor['ocf'] - run(year)[0] - anchor['finance_cost'] - anchor['current_tax'] + anchor['tax_paid']
    ...     figures = 11 + len(year['da']) + len(year['noncash']) + len(year['adjustments'])
    ...     codes.append(tie_code(bridge, figures, unit))
    ...     return ('validated' if max(codes) < 2 else 'calculated, not validated'), bridge
    >>> statuses = [validate(year, anchor) for year, anchor in zip(years, anchors)]
    >>> statuses
    [('validated', Decimal('0')), ('validated', Decimal('0')), ('validated', Decimal('0'))]

The bridge counts eleven rounded figures in every year: reported operating cash flow, net income, six balances and the three named-item figures. It adds one more for each D&A, non-cash and movement line. Three cases fail validation:

- **Acquisition note neither supplied nor typed.** Every line matches its anchor, but year two misses reported operating cash flow by 12, and its 17 rounded figures allow 8.5. The year is calculated, not validated, and its FCF of 47 and the residual stay visible.
- **An altered provider line.** A capex line that differs from the report by 4 never shows "validated".
- **Anchor missing.** The year is not validated either, and the missing figure is named.

    >>> unexplained = dict(years[1], adjustments={})
    >>> validate(unexplained, dict(anchors[1], adjustments={})), run(unexplained)[1]
    (('calculated, not validated', Decimal('12')), Decimal('47'))
    >>> validate(dict(years[2], capex=(D(35), D(9))), anchors[2])[0]
    'calculated, not validated'
    >>> validate(years[0], {key: value for key, value in anchors[0].items() if key != 'lease'})
    ('calculated, not validated', 'anchor missing: lease')

## Tie quarters only for results that use them

A fiscal year is validated by its annual anchors alone. A result that uses interim periods, such as a trailing twelve months built from quarters, also needs the interim ties. Each interim report states its basis. Here the first-quarter, half-year and nine-month reports state cumulative net income of 14, 29 and 44 against an annual 60, so the standalone quarters are the differences. The first-delivery fixture uses one such half-year and first-quarter pair. When the reports instead state three-month figures, the four quarters and the annual figure are five rounded figures within the band.

    >>> year_to_date = [D(14), D(29), D(44), D(60)]
    >>> [b - a for a, b in zip([D(0)] + year_to_date, year_to_date)]
    [Decimal('14'), Decimal('15'), Decimal('15'), Decimal('16')]
    >>> tie_code(sum([D(15), D(15), D(15), D(16)]) - D(60), 5, D(1))
    0

## Recalculate independently

The reference starts from the same supplied lines. It adds the cash effect of each account's change and each named adjustment separately, instead of differencing working-capital totals. It must reproduce every FCF exactly.

    >>> def reference_fcf(year):
    ...     ar, inv, ap = (c - o for c, o in zip(year['closing'], year['opening']))
    ...     moved = sum(year['adjustments'].values())
    ...     return (year['ni'] + sum(year['da']) + sum(year['noncash'].values()) - ar - inv + ap + moved
    ...             - sum(year['capex']) - year['lease'])
    >>> [reference_fcf(year) for year in years] == [fcf for _, fcf, _ in history]
    True

## Run the same method on projected lines

The projected statement lines are supplied with an assumption identity. Net income excludes interest on excess cash. Debt, excluding lease liabilities, is 100 at the last fiscal year end. Net borrowing is an explicit line: 10 is drawn in year two and repaid in year four, so debt is 100 again at the end of year five. Year one may start only from a validated last actual year.

    >>> def forecast_opening(status, closing_owc):
    ...     if status != 'validated':
    ...         return None, 'forecast year one needs a validated last actual year'
    ...     return closing_owc, None
    >>> forecast_opening(statuses[2][0], owc(*years[2]['closing']))
    (Decimal('112'), None)
    >>> forecast_opening('calculated, not validated', owc(*years[2]['closing']))
    (None, 'forecast year one needs a validated last actual year')
    >>> projected = [
    ...     # net income, D&A, stock compensation, deferred tax, closing working capital, capex, lease, net borrowing
    ...     (D(63), D(36), D(5), D(1), D(117), D(42), D(3), D(0)),
    ...     (D(66), D(37), D(6), D(1), D(122), D(44), D(3), D(10)),
    ...     (D(70), D(39), D(6), D(1), D(128), D(46), D(3), D(0)),
    ...     (D(73), D(41), D(6), D(1), D(134), D(49), D(3), D(-10)),
    ...     (D(77), D(43), D(7), D(1), D(140), D(51), D(3), D(0)),
    ... ]
    >>> previous, forecast = forecast_opening(statuses[2][0], owc(*years[2]['closing']))[0], []
    >>> for ni, da, sbc, deferred, closing, capex, lease, _ in projected:
    ...     noncash = {'stock_compensation': sbc, 'deferred_tax': deferred}
    ...     forecast.append(annual_fcf(ni, [da], noncash, previous, closing, [], [capex], lease)[1])
    ...     previous = closing
    >>> forecast
    [Decimal('55'), Decimal('58'), Decimal('61'), Decimal('63'), Decimal('68')]

## Value the forecast at the cost of equity

The valuation adds net borrowing to FCF and discounts the result at the cost of equity. The terminal value uses perpetual growth:

- Year five's lines grow by g, and working capital grows by g times its closing balance.
- The leverage policy is an explicit input. Here debt grows with g, so year six borrows g times the debt of 100.
- Noncontrolling interests valued at 20 are deducted.
- Excess cash is an explicit input with its amount and how it was determined; without one, nothing is added and the result says so. Preferred equity is an explicit input, stated as none here.

The cost of equity of 9%, growth of 2%, the noncontrolling value, excess cash and preferred equity are supplied inputs with no built-in default. The valuation uses FCF before stock-compensation cost, so dilution is not reflected in it. Each year's equity cash flow is treated as paid out in full in that year. The equity value is shown as of the last fiscal year end, with that date labelled. It is not rolled forward or compared with today's market value.

    >>> cost_of_equity, growth, debt = D('0.09'), D('0.02'), D(100)
    >>> assert growth < cost_of_equity
    >>> fcfe = [cash + line[7] for cash, line in zip(forecast, projected)]
    >>> ni5, da5, sbc5, deferred5, owc5, capex5, lease5, _ = projected[-1]
    >>> year_six = (ni5 + da5 + sbc5 + deferred5 - capex5 - lease5) * (1 + growth) - growth * owc5 + growth * debt
    >>> terminal_value = year_six / (cost_of_equity - growth)
    >>> explicit = sum(cash / (1 + cost_of_equity)**year for year, cash in enumerate(fcfe, 1))
    >>> terminal_pv = terminal_value / (1 + cost_of_equity)**5
    >>> def equity_value(present_value, excess_cash, nci_value, preferred):
    ...     notes = ['no excess cash input: nothing added'] if excess_cash is None else ['excess cash: ' + excess_cash[1]]
    ...     notes.append('preferred equity: none' if preferred == 'none' else 'preferred equity deducted')
    ...     added = excess_cash[0] if excess_cash else D(0)
    ...     return present_value + added - nci_value - (D(0) if preferred == 'none' else preferred), notes
    >>> parent_equity, notes = equity_value(explicit + terminal_pv, (D(30), 'analyst estimate of cash above operating needs'),
    ...                                     D(20), 'none')
    >>> fcfe
    [Decimal('55'), Decimal('68'), Decimal('61'), Decimal('53'), Decimal('68')]
    >>> [x.quantize(D('0.01')) for x in (year_six, terminal_value, explicit, terminal_pv, parent_equity)]
    [Decimal('74.68'), Decimal('1066.86'), Decimal('236.54'), Decimal('693.38'), Decimal('939.92')]
    >>> notes
    ['excess cash: analyst estimate of cash above operating needs', 'preferred equity: none']
    >>> equity_value(explicit + terminal_pv, None, D(20), 'none')[1]
    ['no excess cash input: nothing added', 'preferred equity: none']

The independent check rolls value backwards one year at a time from the terminal value.

    >>> check = terminal_value
    >>> for cash in reversed(fcfe):
    ...     check = (cash + check) / (1 + cost_of_equity)
    >>> assert abs(check - (explicit + terminal_pv)) < D('1e-20')

## Yield and withholding

The equity yield uses FCF after interest and before net borrowing, less the noncontrolling share, over the equity market value. Net borrowing enters only the valuation. Net income and the profit attributable to noncontrolling interests come from the supplied table, which validation checked against the anchors: here 3 of 60. The yield uses FCF before stock-compensation cost, so dilution is not reflected in it.

The market value is the closing price times the shares outstanding anchored from the issuer's latest report: 7.60 x 100 = 760. The provider's market capitalization of 765 is only compared with it, and the difference of 5 is shown; it never enters the yield.

    >>> price, shares, provider_capitalization = D('7.60'), anchors[2]['shares_outstanding'], D(765)
    >>> market_value = price * shares
    >>> market_value, provider_capitalization - market_value
    (Decimal('760.00'), Decimal('5.00'))

When net income is zero or negative, the noncontrolling share is undefined and the yield is withheld. A parent share outside 0 to 1 also withholds the yield (decision 33). Consolidated FCF stays visible in every case. Every applicable reason is returned, not only the first.

    >>> def equity_yield(fcf, ni, ni_nci, market_value, status):
    ...     reasons = []
    ...     if status != 'validated':
    ...         reasons.append('year not validated against the annual report')
    ...     if ni <= 0:
    ...         reasons.append('noncontrolling share undefined: net income zero or negative')
    ...     elif not 0 <= ni - ni_nci <= ni:
    ...         reasons.append('parent share outside 0 to 1')
    ...     if market_value is None or market_value <= 0:
    ...         reasons.append('equity market value missing or nonpositive')
    ...     parent_fcf = fcf * (ni - ni_nci) / ni if ni > 0 and 0 <= ni - ni_nci <= ni else None
    ...     value = 100 * parent_fcf / market_value if not reasons else None
    ...     return parent_fcf, value, reasons
    >>> equity_yield(history[2][1], years[2]['ni'], years[2]['ni_nci'], market_value, statuses[2][0])
    (Decimal('51.3'), Decimal('6.75'), [])
    >>> equity_yield(D(47), D(56), D(2), None, 'calculated, not validated')[1:]
    (None, ['year not validated against the annual report', 'equity market value missing or nonpositive'])
    >>> [equity_yield(D(30), ni, D(0), D(760), 'validated')[2] for ni in (D(0), D(-5))]
    [['noncontrolling share undefined: net income zero or negative'], ['noncontrolling share undefined: net income zero or negative']]
    >>> equity_yield(D(54), D(60), D(-4), D(760), 'validated')
    (None, None, ['parent share outside 0 to 1'])

Run from the repository root with `python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-net-income-example.md`. The run checks the worked example only. Production acceptance also requires the approved method to replay from identified statement lines and stated assumptions.
