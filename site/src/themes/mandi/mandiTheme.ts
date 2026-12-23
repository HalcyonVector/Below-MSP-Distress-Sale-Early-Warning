import {defineTheme} from '@astryxdesign/core/theme';
import {neutralTheme} from '@astryxdesign/theme-neutral/built';

/*
 * A walk through a mandi yard. Light mode is the limewashed wall of the
 * auction shed, with warm ink; dark mode is the chalk rate board hung on it. Vermilion marks a sale below MSP; grain gold marks
 * a sale at or above it. Every colour on the page resolves to one of these.
 */
const board = 'oklch(23% 0.042 165)';
const boardDeep = 'oklch(18% 0.036 165)';
const boardRaised = 'oklch(28% 0.045 165)';
const chalk = 'oklch(94% 0.014 120)';
const chalkMuted = 'oklch(78% 0.03 140)';
const slip = 'oklch(94.5% 0.024 84)';
const slipWell = 'oklch(90% 0.032 80)';
const slipInk = 'oklch(24% 0.03 45)';
const slipMuted = 'oklch(43% 0.035 55)';

export const mandiTheme = defineTheme({
  extends: neutralTheme,
  name: 'mandi-board',
  typography: {
    body: {family: 'Public Sans', fallbacks: 'ui-sans-serif, system-ui, sans-serif'},
    heading: {family: 'Khand', fallbacks: '"Arial Narrow", ui-sans-serif, sans-serif'},
  },
  radius: {base: 2, multiplier: 1},
  tokens: {
    '--color-background-body': [slip, board],
    '--color-background-surface': [slip, board],
    '--color-background-muted': [slipWell, boardRaised],
    '--color-background-card': [slip, boardRaised],
    '--color-background-popover': [slip, boardRaised],
    '--color-text-primary': [slipInk, chalk],
    '--color-text-secondary': [slipMuted, chalkMuted],
    '--color-icon-primary': [slipInk, chalk],
    '--color-icon-secondary': [slipMuted, chalkMuted],
    '--color-border': ['oklch(81% 0.035 76)', 'oklch(38% 0.04 160)'],
    '--color-border-control': ['oklch(58% 0.04 60)', 'oklch(55% 0.04 150)'],
    '--color-border-emphasized': [slipInk, chalk],
    '--color-accent': ['oklch(52% 0.19 32)', 'oklch(68% 0.18 34)'],
    '--color-text-accent': ['oklch(48% 0.19 32)', 'oklch(74% 0.16 36)'],
    '--color-icon-accent': ['oklch(48% 0.19 32)', 'oklch(74% 0.16 36)'],
    '--color-accent-muted': ['oklch(90% 0.05 40)', 'oklch(34% 0.08 34)'],
    '--color-on-accent': ['oklch(98% 0.01 60)', 'oklch(16% 0.03 34)'],
  },
  localTokens: {
    '--mandi-board': board,
    '--mandi-board-deep': boardDeep,
    '--mandi-board-raised': boardRaised,
    '--mandi-chalk': chalk,
    '--mandi-chalk-muted': chalkMuted,
    '--mandi-slip': slip,
    '--mandi-slip-well': slipWell,
    '--mandi-slip-ink': slipInk,
    '--mandi-slip-muted': slipMuted,
    '--mandi-below': 'oklch(66% 0.19 33)',
    '--mandi-below-deep': 'oklch(50% 0.18 30)',
    '--mandi-below-soft': 'oklch(42% 0.1 32)',
    '--mandi-grain': 'oklch(82% 0.12 86)',
    '--mandi-grain-soft': 'oklch(52% 0.07 100)',
    '--mandi-empty': 'oklch(30% 0.03 165)',
    '--mandi-focus': 'oklch(78% 0.17 86)',
    '--mandi-rule': 'oklch(40% 0.04 160)',
    '--mandi-rule-slip': 'oklch(80% 0.03 120)',
    // Yard materials: the board's wooden frame, jute sacking, the blue tarpaulin the
    // grain is heaped on, the red cloth of a bahi-khata and the carbon ink of a slip.
    '--mandi-wood': 'oklch(44% 0.07 58)',
    '--mandi-wood-deep': 'oklch(32% 0.055 52)',
    '--mandi-wood-light': 'oklch(54% 0.08 62)',
    '--mandi-slate': 'oklch(21% 0.03 170)',
    '--mandi-jute': 'oklch(66% 0.075 78)',
    '--mandi-jute-deep': 'oklch(52% 0.07 70)',
    '--mandi-tarp': 'oklch(42% 0.1 250)',
    '--mandi-tarp-deep': 'oklch(34% 0.09 252)',
    '--mandi-tarp-fold': 'oklch(48% 0.1 248)',
    '--mandi-khata': 'oklch(40% 0.15 26)',
    '--mandi-khata-deep': 'oklch(31% 0.12 24)',
    '--mandi-thread': 'oklch(80% 0.11 85)',
    '--mandi-carbon': 'oklch(40% 0.15 268)',
    '--mandi-paper': 'oklch(96% 0.012 95)',
    '--mandi-paper-line': 'oklch(84% 0.04 230)',
    '--mandi-margin': 'oklch(62% 0.16 25)',
    '--mandi-shadow': 'oklch(10% 0.02 165)',
    '--mandi-map-0': 'oklch(84% 0.09 88)',
    '--mandi-map-1': 'oklch(78% 0.11 62)',
    '--mandi-map-2': 'oklch(70% 0.15 45)',
    '--mandi-map-3': 'oklch(60% 0.18 34)',
    '--mandi-map-4': 'oklch(48% 0.17 28)',
    '--mandi-map-none': 'oklch(92% 0.02 100)',
    // The rest of the yard: limewash blotches on the shed wall, the red-oxide cement
    // floor, the mustard notice board with maroon lettering, and the godown shutter.
    '--mandi-lime-blot': 'oklch(90.5% 0.038 78)',
    '--mandi-rule-lime': 'oklch(81% 0.035 76)',
    '--mandi-grain-deep': 'oklch(58% 0.12 72)',
    '--mandi-shade': 'oklch(32% 0.05 50)',
    '--mandi-oxide': 'oklch(40% 0.1 32)',
    '--mandi-oxide-deep': 'oklch(33% 0.085 30)',
    '--mandi-oxide-light': 'oklch(46% 0.1 36)',
    '--mandi-sign': 'oklch(83% 0.14 88)',
    '--mandi-sign-deep': 'oklch(74% 0.14 80)',
    '--mandi-sign-ink': 'oklch(30% 0.1 22)',
    '--mandi-shutter': 'oklch(42% 0.06 212)',
    '--mandi-shutter-deep': 'oklch(35% 0.055 215)',
    '--mandi-shutter-light': 'oklch(50% 0.06 208)',
  },
});
