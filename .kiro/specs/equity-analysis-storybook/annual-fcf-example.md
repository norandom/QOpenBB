# Review the annual cash-flow calculation

This executable example illustrates the EBIT-based free cash flow to the firm (FCFF) formula already documented in the [house notes](../../../.agents/skills/qopenbb-financial-modeling/references/house-methods.md#why-fcff-and-when-fcfe). Its purpose is to let a reviewer challenge the signs, timing and cash-flow basis before choosing the production method. All amounts are invented and in millions of one currency. The owner has specified the three historical years, five forecast years and terminal value. The EBIT basis, forecast drivers, year-end discount timing and terminal convention below are example assumptions.

## Reconstruct the historical years

Use EBIT after operating tax, add depreciation and amortization, deduct the increase in operating working capital, then deduct capital spending. Expenses for tax and capital spending are shown as positive amounts to deduct. For this example the change in operating working capital consists solely of operating movements. The first historical year needs an opening balance.

    >>> from decimal import Decimal as D
    >>> def fcff(ebit, tax_rate, depreciation, opening_wc, closing_wc, capex):
    ...     return ebit * (1 - tax_rate) + depreciation - (closing_wc - opening_wc) - capex
    >>> tax = D('0.20')
    >>> actuals = [(80, 10, 20, 24, 14), (90, 10, 24, 28, 14), (100, 10, 28, 32, 14)]
    >>> [fcff(ebit, tax, da, opening, closing, capex) for ebit, da, opening, closing, capex in actuals]
    [Decimal('56.00'), Decimal('64.00'), Decimal('72.00')]

## Project the annual cash flows

Assume annual EBIT increases by 10 and operating working capital increases by 4 annually. Hold the tax rate, depreciation and annual capex at their last historical levels. Year one starts from the final historical closing balance.

    >>> ebit, da, _, closing_wc, capex = actuals[-1]
    >>> forecast = []
    >>> for year in range(1, 6):
    ...     ebit += 10
    ...     opening_wc, closing_wc = closing_wc, closing_wc + 4
    ...     forecast.append(fcff(ebit, tax, da, opening_wc, closing_wc, capex))
    >>> forecast
    [Decimal('80.00'), Decimal('88.00'), Decimal('96.00'), Decimal('104.00'), Decimal('112.00')]

## Value cash flows after year five

For this illustration assume EBIT stays at 150 after year five, annual replacement capex equals depreciation, and operating working capital stays level. Normalized annual FCFF is then 120. With zero perpetual growth and a 10% WACC, terminal enterprise value at the end of year five is 1,200. Discount the five explicit cash flows and terminal value to the start of year one. Check the result independently by rolling value backwards one year at a time.

    >>> wacc, growth = D('0.10'), D('0')
    >>> terminal_cash = fcff(ebit, tax, da, closing_wc, closing_wc, da)
    >>> assert growth < wacc
    >>> terminal_value = terminal_cash / (wacc - growth)
    >>> assert terminal_cash == 120 and terminal_value == 1200
    >>> enterprise_value = sum(flow / (1 + wacc)**year for year, flow in enumerate(forecast, 1))
    >>> enterprise_value += terminal_value / (1 + wacc)**5
    >>> enterprise_value.quantize(D('0.01'))
    Decimal('1103.26')
    >>> check = terminal_value
    >>> for cash in reversed(forecast):
    ...     check = (cash + check) / (1 + wacc)
    >>> assert abs(check - enterprise_value) < D('1e-20')

Run from the repository root with `python3 -m doctest .kiro/specs/equity-analysis-storybook/annual-fcf-example.md`. This checks the worked example. Production acceptance also requires replaying the approved method from identified statement lines and forecast assumptions.
