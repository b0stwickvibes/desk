/**
 * JRK OKLCH palette — shared across PitGrid, CommandCenter, MarketPulse, PatternEngine, PitOrbit.
 *
 * CONFLICT NOTE (values that differ across files — majority wins here):
 *   panelInner : PitGrid/CommandCenter use 0.205; PitOrbit uses 0.20
 *   hairline   : PitGrid/CommandCenter/PatternEngine/MarketPulse use / 0.32; PitOrbit uses / 0.35
 *   fg         : majority use 0.94; PitOrbit uses 0.92
 *   faint      : majority use 0.54; PitOrbit uses 0.52
 *
 * PitOrbit imports JRK and spreads JRK_ORBIT_OVERRIDES to preserve its original values.
 */
export const JRK = {
  // Void backgrounds
  void:       'oklch(0.13 0.02 265)',
  voidDeep:   'oklch(0.10 0.025 265)',
  panel:      'oklch(0.17 0.025 265)',
  panelInner: 'oklch(0.205 0.022 265)',

  // Hairline borders
  hairline:   'oklch(0.45 0.03 265 / 0.32)',
  hairlineHi: 'oklch(0.62 0.04 265 / 0.45)',

  // Gold primaries
  gold:       'oklch(0.82 0.16 85)',
  goldDim:    'oklch(0.70 0.12 85)',
  amber:      'oklch(0.78 0.17 65)',

  // Semantic
  approve:    'oklch(0.80 0.18 150)',
  veto:       'oklch(0.62 0.23 25)',
  info:       'oklch(0.82 0.13 195)',

  // Text
  fg:         'oklch(0.94 0.01 265)',
  muted:      'oklch(0.72 0.015 265)',
  faint:      'oklch(0.54 0.015 265)',
  fainter:    'oklch(0.42 0.012 265)',

  // Saturated phase colors (for SVG direct-use — never use CSS vars inside SVG attributes)
  intel:      'oklch(0.72 0.18 215)',
  entry:      'oklch(0.80 0.19 65)',
  exec:       'oklch(0.76 0.20 145)',
  learn:      'oklch(0.72 0.20 305)',
} as const

export type JrkTokens = typeof JRK
