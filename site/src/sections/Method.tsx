import type {SiteData} from '../lib/data';
import {dayRange, int, pct} from '../lib/format';

export function Method({data}: {data: SiteData}) {
  const live = data.live;
  const q = live.quality;
  const grade = q.retained_rows ? q.unreported_grade_rows / q.retained_rows : null;
  const match = q.retained_rows ? q.arrival_matched_rows / q.retained_rows : null;
  const weighted = live.pairs.filter((p) => p.weighted_modal).length;
  return (
    <section className="band" id="method" aria-labelledby="method-title">
      <div className="wrap">
        <div className="split">
          <div className="head">
            <h2 className="h2" id="method-title">How a quote becomes a shortfall</h2>
            <p className="body muted">
              A quote counts when its crop has an MSP for that marketing season and its grade is eligible. The
              share is quintals sold below MSP over all matched quintals. The shortfall is the gap per quintal
              times those quintals, in crore.
            </p>
          </div>
          <div>
            <dl className="facts">
              <div>
                <dt>Quote rows with matched arrivals</dt>
                <dd className="num">{pct(match, 0)}</dd>
              </div>
              <div>
                <dt>Rows with no grade stated</dt>
                <dd className="num">{pct(grade, 0)}</dd>
              </div>
              <div>
                <dt>Mandi-crop pairs flagged by the screen</dt>
                <dd className="num">{int(q.flagged_pairs)} of {int(q.pairs)}</dd>
              </div>
            </dl>
            <ul className="limits small">
              <li>
                Modal price is the most common quote of the day, not every sale. {int(weighted)} of {int(live.pairs.length)} live
                pairs use Agmarknet’s market-day weighted modal.
              </li>
              <li>Arrivals cover what mandis report. Sales to traders outside the mandi are not in the data.</li>
              <li>
                The repeated-price and flat-arrival screen needs a run of history to fire. The live window covers
                only {dayRange(live.window_days[0], live.window_days[1])}, so a zero here is not a clean bill.
              </li>
              <li>
                The warning model learned from {data.model.coverage?.length ?? 0} CEDA district panels and scores
                mandis it never saw. Its live scores are checked against outcomes as each target day locks.
              </li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}
