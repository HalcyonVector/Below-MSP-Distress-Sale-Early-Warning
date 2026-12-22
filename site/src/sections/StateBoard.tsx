import type {SiteData} from '../lib/data';
import {cropName, crore, int, pct, stateName, two} from '../lib/format';

const SACKS = 12;
const SACK_W = 16;
/* A filled jute sack: a pillow with a tied neck, drawn at x. */
function sackPath(x: number) {
  const l = x + 1.5;
  const r = x + SACK_W - 1.5;
  const m = x + SACK_W / 2;
  return `M${l + 2} 9 Q${l} 9 ${l} 13 V25 Q${l} 28 ${l + 3} 28 H${r - 3} Q${r} 28 ${r} 25 V13 Q${r} 9 ${r - 2} 9 L${m + 2} 7 L${m + 3} 4 L${m - 3} 4 L${m - 2} 7 Z`;
}

export function StateBoard({data}: {data: SiteData}) {
  const live = data.live;
  const crops = live.crops.map((c) => c.crop);
  const states = live.states_table.filter((s) => (s.arrivals_qtl ?? 0) > 0).slice(0, 12);
  const cells = new Map(live.crop_states.map((c) => [`${c.state}|${c.crop}`, c]));
  const maxArrivals = Math.max(...live.crop_states.map((c) => c.arrivals_qtl ?? 0));
  const lead = live.crop_states[0];
  const total = live.headline.shortfall_crore ?? 0;
  const leadShare = lead.shortfall_crore && total ? lead.shortfall_crore / total : null;
  const rest = live.states_table.length - states.length;

  return (
    <section className="band band--deep" id="where" aria-labelledby="where-title">
      <div className="wrap">
        <div className="head">
          <h2 className="h2" id="where-title">
            {stateName(lead.state)} {cropName(lead.crop).toLowerCase()} holds {pct(leadShare, 0)} of the gap
          </h2>
          <p className="body muted">
            Each row of sacks is one state and crop. The number of sacks is the quantity that arrived; the vermilion
            sacks sold below MSP. States are ordered by estimated shortfall.
          </p>
        </div>
        <svg className="sr-only" aria-hidden="true" focusable="false">
          <defs>
            <pattern id="jute" width="4" height="4" patternUnits="userSpaceOnUse">
              <rect width="4" height="4" fill="var(--mandi-jute)" />
              <path d="M0 1h4M0 3h4" stroke="var(--mandi-jute-deep)" strokeWidth="0.7" />
              <path d="M1 0v4M3 0v4" stroke="var(--mandi-jute-deep)" strokeWidth="0.45" opacity="0.7" />
            </pattern>
            <pattern id="jute-red" width="4" height="4" patternUnits="userSpaceOnUse">
              <rect width="4" height="4" fill="var(--mandi-below)" />
              <path d="M0 1h4M0 3h4" stroke="var(--mandi-below-deep)" strokeWidth="0.7" />
              <path d="M1 0v4M3 0v4" stroke="var(--mandi-below-deep)" strokeWidth="0.45" opacity="0.7" />
            </pattern>
          </defs>
        </svg>
        <div className="board-wrap">
          <table className="board">
            <caption className="sr-only">Below-MSP share and estimated shortfall by state and crop</caption>
            <thead>
              <tr>
                <th scope="col">State</th>
                {crops.map((c) => <th scope="col" key={c} className="board__cell">{cropName(c)}</th>)}
                <th scope="col" className="num">Below MSP</th>
                <th scope="col" className="num">Shortfall, ₹ crore</th>
              </tr>
            </thead>
            <tbody>
              {states.map((s) => (
                <tr key={s.state}>
                  <th scope="row">{stateName(s.state)}</th>
                  {crops.map((crop) => {
                    const cell = cells.get(`${s.state}|${crop}`);
                    if (!cell || !cell.arrivals_qtl) {
                      return <td key={crop} className="board__cell"><span className="sr-only">No quotes</span></td>;
                    }
                    const n = Math.max(0.35, (cell.arrivals_qtl / maxArrivals) * SACKS);
                    const belowW = n * (cell.share ?? 0) * SACK_W;
                    const sacks = Array.from({length: Math.ceil(n)}, (_, i) => i);
                    const clip = `below-${s.state}-${crop}`;
                    const fullW = n * SACK_W;
                    return (
                      <td key={crop} className="board__cell">
                        <span className="tile" title={`${int(cell.arrivals_qtl)} quintals, ${pct(cell.share)} below MSP, ${crore(cell.shortfall_crore)}`}>
                          <svg viewBox={`0 0 ${SACKS * SACK_W + 4} 30`} preserveAspectRatio="xMinYMid meet" aria-hidden="true">
                            <defs>
                              <clipPath id={`all-${clip}`}><rect x={0} y={0} width={fullW} height={30} /></clipPath>
                              <clipPath id={clip}><rect x={0} y={0} width={belowW} height={30} /></clipPath>
                            </defs>
                            <g clipPath={`url(#all-${clip})`}>
                              {sacks.map((i) => <path key={i} className="sack" d={sackPath(i * SACK_W)} />)}
                            </g>
                            <g clipPath={`url(#${clip})`}>
                              {sacks.map((i) => <path key={i} className="sack sack--below" d={sackPath(i * SACK_W)} />)}
                            </g>
                          </svg>
                        </span>
                        <span className="sr-only">{int(cell.arrivals_qtl)} quintals, {pct(cell.share)} below MSP</span>
                      </td>
                    );
                  })}
                  <td className="num">{pct(s.share)}</td>
                  <td className="num board__shortfall">{two(s.shortfall_crore)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted figure-caption">
          Twelve sacks stand for the largest state-crop arrival, {int(maxArrivals)} quintals, so one sack is about {int(maxArrivals / SACKS)} quintals. An empty cell had no quote.
          {rest > 0 ? ` ${rest} more states with smaller arrivals are in the ledger below.` : ''}
        </p>
      </div>
    </section>
  );
}
