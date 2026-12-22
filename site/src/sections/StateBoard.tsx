import type {SiteData} from '../lib/data';
import {cropName, crore, int, pct, stateName, two} from '../lib/format';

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
            Each bar is one state and crop. Its length is the quantity that arrived; the vermilion part sold
            below MSP. States are ordered by estimated shortfall.
          </p>
        </div>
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
                    const width = Math.max(2, (cell.arrivals_qtl / maxArrivals) * 100);
                    const below = width * (cell.share ?? 0);
                    return (
                      <td key={crop} className="board__cell">
                        <span className="tile" title={`${int(cell.arrivals_qtl)} quintals, ${pct(cell.share)} below MSP, ${crore(cell.shortfall_crore)}`}>
                          <svg viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">
                            <rect x={0} y={8} width={width} height={14} fill="var(--mandi-grain-soft)" />
                            <rect x={0} y={8} width={below} height={14} fill="var(--mandi-below)" />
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
          Bar length is scaled to the largest state-crop arrival, {int(maxArrivals)} quintals. An empty cell had no quote.
          {rest > 0 ? ` ${rest} more states with smaller arrivals are in the ledger below.` : ''}
        </p>
      </div>
    </section>
  );
}
