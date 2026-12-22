import type {SiteData, Pair} from '../lib/data';
import {cropName, crore, dayRange, int, pct} from '../lib/format';

/* Arrival-weighted median modal price, the rate a buyer would chalk up for the day. */
function boardRate(pairs: Pair[]) {
  const rows = pairs.filter((p) => p.arrivals).sort((a, b) => a.modal - b.modal);
  const total = rows.reduce((s, p) => s + (p.arrivals ?? 0), 0);
  let run = 0;
  for (const p of rows) {
    run += p.arrivals ?? 0;
    if (run >= total / 2) return p.modal;
  }
  return null;
}

/* The board chalks up the crops with the largest shortfall; the rest are summed in one line. */
const BOARD_ROWS = 5;

export function Hero({data}: {data: SiteData}) {
  const live = data.live;
  const share = live.headline.share ?? 0;
  const [first, last] = live.window_days;
  const ranked = [...live.crops].sort((a, b) => (b.shortfall_crore ?? 0) - (a.shortfall_crore ?? 0));
  const rows = ranked.slice(0, BOARD_ROWS).map((c) => {
    const pairs = live.pairs.filter((p) => p.crop === c.crop);
    return {...c, msp: pairs[0]?.msp ?? null, rate: boardRate(pairs)};
  });
  const rest = ranked.slice(BOARD_ROWS);
  const restGap = rest.reduce((s, c) => s + (c.shortfall_crore ?? 0), 0);

  return (
    <header className="hero" id="top">
      <div className="wrap">
        <div className="rateboard">
          <div className="rateboard__slate">
            <p className="rateboard__sign">Mandi rates, {dayRange(first, last)}</p>
            <div className="rateboard__grid">
              <div className="rateboard__head">
                <h1 className="display">{Math.round(share * 100)}% of mandi produce sold below MSP</h1>
                <p className="lede chalk-muted">
                  Arrival-weighted quotes from {int(live.mandis)} mandis in {live.states} states, set against the
                  price the government promises.
                </p>
                <div className="hero__actions">
                  <a className="button" href="#warnings">See the 7-day warnings</a>
                  <a className="textlink" href="#ledger">Find a mandi</a>
                </div>
              </div>
              <div className="rates-wrap">
                <table className="rates">
                  <caption className="sr-only">
                    Today&rsquo;s rates by crop: MSP, the arrival-weighted median mandi rate, the share of arrivals
                    sold below MSP and the estimated shortfall
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Crop</th>
                      <th scope="col" className="num">MSP</th>
                      <th scope="col" className="num">Mandi rate</th>
                      <th scope="col" className="num">Below MSP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((r) => {
                      const under = r.rate != null && r.msp != null && r.rate < r.msp;
                      return (
                        <tr key={r.crop}>
                          <th scope="row">
                            <span className="rates__crop">{cropName(r.crop)}</span>
                          </th>
                          <td className="num chalk-figure">{int(r.msp)}</td>
                          <td className={`num chalk-figure${under ? ' chalk-figure--below' : ''}`}>{int(r.rate)}</td>
                          <td className="num">
                            <span className="chalk-figure chalk-figure--below">{pct(r.share, 0)}</span>
                            <span className="rates__sub">{crore(r.shortfall_crore)}</span>
                          </td>
                        </tr>
                      );
                    })}
                    {rest.length > 0 && (
                      <tr className="rates__rest">
                        <th scope="row">{rest.length} more crops</th>
                        <td colSpan={3} className="num">{crore(restGap)}</td>
                      </tr>
                    )}
                  </tbody>
                  <tfoot>
                    <tr>
                      <th scope="row">Shortfall to farmers</th>
                      <td colSpan={3} className="num">
                        <span className="chalk-figure chalk-figure--total">{crore(live.headline.shortfall_crore)}</span>
                        <span className="rates__sub">on {int(live.headline.below_arrivals_qtl)} quintals sold below MSP</span>
                      </td>
                    </tr>
                  </tfoot>
                </table>
                <p className="rates__note">
                  ₹ a quintal. Mandi rate is the arrival-weighted median modal price. Latest report{' '}
                  {dayRange(last, last)}, {pct(live.national_daily.at(-1)?.arrival_match_rate ?? null, 0)} of
                  arrivals matched to a price.
                </p>
              </div>
            </div>
          </div>
          <div className="rateboard__ledge" aria-hidden="true"><span className="chalkstick" /></div>
        </div>
      </div>
    </header>
  );
}
