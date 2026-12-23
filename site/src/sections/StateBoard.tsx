import type {SiteData} from '../lib/data';
import {cropName, crore, int, pct, stateName} from '../lib/format';

/* Each lot is drawn as twenty sacks on a pallet, one sack per 5% of its arrivals. */
const SACKS = 20;
const SACK_W = 28;
const SACK_H = 40;
const LOTS = 10;
const W = SACKS * SACK_W;
const H = SACK_H + 10;

/* A filled jute sack: a pillow with a tied neck, drawn at x. */
function sackPath(x: number) {
  const l = x + 2;
  const r = x + SACK_W - 2;
  const m = x + SACK_W / 2;
  return `M${l + 3} 12 Q${l} 12 ${l} 18 V${SACK_H - 4} Q${l} ${SACK_H} ${l + 4} ${SACK_H} H${r - 4} Q${r} ${SACK_H} ${r} ${SACK_H - 4} V18 Q${r} 12 ${r - 3} 12 L${m + 3} 9 L${m + 4} 4 L${m - 4} 4 L${m - 3} 9 Z`;
}

export function StateBoard({data}: {data: SiteData}) {
  const live = data.live;
  const total = live.headline.shortfall_crore ?? 0;
  const weighed = live.crop_states.filter((c) => (c.arrivals_qtl ?? 0) > 0);
  const lots = [...weighed].sort((a, b) => (b.shortfall_crore ?? 0) - (a.shortfall_crore ?? 0)).slice(0, LOTS);
  const held = lots.reduce((s, c) => s + (c.shortfall_crore ?? 0), 0);
  const rest = weighed.length - lots.length;
  const lead = lots[0];

  return (
    <section className="band" id="where" aria-labelledby="where-title">
      <div className="wrap">
        <div className="head">
          <h2 className="h2" id="where-title">
            Ten state crops hold {pct(total ? held / total : null, 0)} of the gap
          </h2>
          <p className="body muted">
            Each stack is one state&rsquo;s arrivals of one crop, twenty sacks to the lot. The vermilion sacks sold below
            MSP. {lead && `${stateName(lead.state)} ${cropName(lead.crop).toLowerCase()} alone is ${crore(lead.shortfall_crore)}.`}
          </p>
        </div>
        <svg className="sr-only" aria-hidden="true" focusable="false">
          <defs>
            <pattern id="jute" width="5" height="5" patternUnits="userSpaceOnUse">
              <rect width="5" height="5" fill="var(--mandi-jute)" />
              <path d="M0 1.2h5M0 3.7h5" stroke="var(--mandi-jute-deep)" strokeWidth="0.8" />
              <path d="M1.2 0v5M3.7 0v5" stroke="var(--mandi-jute-deep)" strokeWidth="0.5" opacity="0.7" />
            </pattern>
            <pattern id="jute-red" width="5" height="5" patternUnits="userSpaceOnUse">
              <rect width="5" height="5" fill="var(--mandi-below)" />
              <path d="M0 1.2h5M0 3.7h5" stroke="var(--mandi-below-deep)" strokeWidth="0.8" />
              <path d="M1.2 0v5M3.7 0v5" stroke="var(--mandi-below-deep)" strokeWidth="0.5" opacity="0.7" />
            </pattern>
          </defs>
        </svg>
        <ol className="godown">
          {lots.map((c) => {
            const below = (c.share ?? 0) * W;
            const clip = `lot-${c.state}-${c.crop}`;
            const label = `${stateName(c.state)}, ${cropName(c.crop).toLowerCase()}`;
            return (
              <li className="lot" key={`${c.state}|${c.crop}`}>
                <p className="lot__name">
                  <span className="lot__state">{stateName(c.state)}</span>
                  <span className="lot__crop">{cropName(c.crop)}</span>
                </p>
                <svg className="lot__stack" viewBox={`0 0 ${W} ${H}`} role="img"
                  aria-label={`${label}: ${int(c.arrivals_qtl)} quintals, ${pct(c.share)} sold below MSP`}>
                  <defs>
                    <clipPath id={clip}><rect x={0} y={0} width={below} height={H} /></clipPath>
                  </defs>
                  <rect className="lot__pallet" x={0} y={SACK_H} width={W} height={5} />
                  <rect className="lot__pallet-foot" x={6} y={SACK_H + 5} width={W - 12} height={5} />
                  {Array.from({length: SACKS}, (_, i) => <path key={i} className="sack" d={sackPath(i * SACK_W)} />)}
                  <g clipPath={`url(#${clip})`}>
                    {Array.from({length: SACKS}, (_, i) => <path key={i} className="sack sack--below" d={sackPath(i * SACK_W)} />)}
                  </g>
                </svg>
                <p className="lot__gap">
                  <span className="lot__crore num">{crore(c.shortfall_crore)}</span>
                  <span className="lot__meta small muted num">{pct(c.share, 0)} of {int(c.arrivals_qtl)} qtl below</span>
                </p>
              </li>
            );
          })}
        </ol>
        <p className="small muted figure-caption">
          One sack is 5% of that lot&rsquo;s matched arrivals, so the stacks compare shares, not tonnage; the quintals
          are beside each one.{rest > 0 ? ` ${int(rest)} smaller state crops make up the rest of the gap and are in the ledger below.` : ''}
        </p>
      </div>
    </section>
  );
}
