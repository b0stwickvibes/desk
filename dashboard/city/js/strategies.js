export const strategies = {
  'ibs-qqq': {
    name: 'Nasdaq Dip Buyer', code: 'QQQ → QQQM',
    purpose: 'Looks for a Nasdaq-100 rebound after a weak finish.',
    rule: 'Internal Bar Strength (IBS) measures where QQQ sits between its daily low and high. The paper trade uses QQQM, which tracks the same index.',
  },
  'ibs-spy': {
    name: 'S&P Dip Buyer', code: 'SPY → SPYM',
    purpose: 'Looks for an S&P 500 rebound after a weak finish.',
    rule: 'Internal Bar Strength (IBS) measures where SPY sits between its daily low and high. The paper trade uses SPYM, which tracks the same index.',
  },
  'month-tlt': {
    name: 'Treasury Trader', code: 'TLT',
    purpose: 'Holds long-term US Treasury bonds for the final five trading days of each month.',
    rule: 'TLT is a fund that holds US government bonds with more than 20 years to maturity. The rule uses the opening price on day one and a near-close price on the final day.',
  },
  'vol-spy': {
    name: 'Risk Manager', code: 'SPY',
    purpose: 'Adjusts its own S&P 500 investment as the market gets calmer or more turbulent.',
    rule: 'This independent strategy measures 20 daily price moves and targets 15% annual volatility. After the initial allocation it adjusts only for changes over 10 percentage points. The percentage applies to the portion set aside for SPY, not the entire account or the other towers.',
  },
};
