import {useState} from 'react';
import type {HistoryWeek, SiteData} from '../lib/data';
import {cropName, int, longDate, pct, stateName} from '../lib/format';

const W = 1200;
const LEFT = 220;
const ROW = 34;
const ROW_GAP = 14;
const DAY = 86400000;

function colour(share: number | null) {
  if (share == null) return 'var(--mandi-empty)';
  if (share === 0) return 'var(--mandi-grain-soft)';
  if (share < 0.25) return 'var(--mandi-below-soft)';
  if (share < 0.6) return 'var(--mandi-below-deep)';
  return 'var(--mandi-below)';
}

export function History({data}: {data: SiteData}) {
  const history = data.history;
  const [active, setActive] = useState<{panel: string; week: HistoryWeek} | null>(null);
  if (!history) return null;
  const start = Date.parse(history.start);
  const end = Date.parse(history.end);
  const plotW = W - LEFT - 10;
  const x = (iso: string) => LEFT + ((Date.parse(iso) - start) / (end - start)) * plotW;
  const cellW = (7 * DAY / (end - start)) * plotW;
  const panels = history.panels;
  const H = panels.length * (ROW + ROW_GAP) + 40;
  const lead = [...panels].sort((a, b) => b.below_days / b.quote_days - a.below_days / a.quote_days)[0];
  const seasons: string[] = [];
  for (let y = Number(history.start.slice(0, 4)); y <= Number(history.end.slice(0, 4)); y++) {
    for (const md of ['04-01', '10-01']) {
      const iso = `${y}-${md}`;
      if (iso >= history.start && iso <= history.end) seasons.push(iso);
    }
  }

  return (
    <section className="band band--deep" id="history" aria-labelledby="history-title">
      <div className="wrap">
        <div className="head">
          <h2 className="h2" id="history-title">
            {stateName(lead.district)} {cropName(lead.crop).toLowerCase()} sat below MSP on {pct(lead.below_days / lead.quote_days, 0)} of quote days
          </h2>
          <p className="body muted">
            Four marketing seasons of Ashoka CEDA history, {longDate(history.start)} to {longDate(history.end)},
            for the districts the model was tested on. Each cell is a week; its colour is the arrival-weighted
            share sold below MSP.
          </p>
        </div>
        <div className="rateboard rateboard--register">
        <figure className="calendar rateboard__slate">
          <div className="chart-scroll" tabIndex={0} aria-label="Season calendar, scrolls sideways on small screens">
          <svg viewBox={`0 0 ${W} ${H}`} role="img"
            aria-label={`Weekly below-MSP share for ${panels.length} district and crop panels. ${panels.map((p) => `${stateName(p.district)} ${cropName(p.crop)}: below MSP on ${p.below_days} of ${p.quote_days} quote days`).join('. ')}.`}
            onPointerLeave={() => setActive(null)}>
            {seasons.map((iso) => (
              <g key={iso}>
                <line className="calendar__season" x1={x(iso)} x2={x(iso)} y1={0} y2={H - 30} />
                <text x={x(iso) + 4} y={H - 12}>{iso.endsWith('04-01') ? `Rabi ${iso.slice(0, 4)}` : `Kharif ${iso.slice(0, 4)}`}</text>
              </g>
            ))}
            {panels.map((p, i) => {
              const y = i * (ROW + ROW_GAP);
              const key = `${p.state}|${p.district}|${p.crop}`;
              return (
                <g key={key}>
                  <text className="calendar__panel" x={0} y={y + 18}>{stateName(p.district)}, {cropName(p.crop)}</text>
                  <text x={0} y={y + 34}>{p.mandis} {p.mandis === 1 ? 'mandi' : 'mandis'}, {int(p.quote_days)} quote days</text>
                  {p.weeks.map((w) => (
                    <rect key={w.week} className="calendar__cell" x={x(w.week)} y={y} width={Math.max(1.5, cellW - 0.6)}
                      height={ROW} fill={colour(w.share)}
                      onPointerEnter={() => setActive({panel: `${stateName(p.district)} ${cropName(p.crop).toLowerCase()}`, week: w})} />
                  ))}
                </g>
              );
            })}
          </svg>
          </div>
          <p className="small num floor__readout" aria-live="polite">
            {active
              ? `${active.panel}, week of ${longDate(active.week.week)}: ${active.week.share == null ? 'no matched arrivals' : `${pct(active.week.share, 0)} of arrivals below MSP`}, ${active.week.quotes} mandi-day quotes, median price ${pct(active.week.median_ratio, 0)} of MSP.`
              : 'Point at a week to read it.'}
          </p>
          <figcaption className="scale small muted">
            <span><span className="swatch swatch--square" style={{background: 'var(--mandi-grain-soft)'}} aria-hidden="true" />None below</span>
            <span><span className="swatch swatch--square" style={{background: 'var(--mandi-below-soft)'}} aria-hidden="true" />Under 25%</span>
            <span><span className="swatch swatch--square" style={{background: 'var(--mandi-below-deep)'}} aria-hidden="true" />25 to 60%</span>
            <span><span className="swatch swatch--square" style={{background: 'var(--mandi-below)'}} aria-hidden="true" />60% or more</span>
            <span><span className="swatch swatch--square" style={{background: 'var(--mandi-empty)'}} aria-hidden="true" />No quantity matched</span>
            <span>Blank weeks had no quote.</span>
          </figcaption>
        </figure>
        </div>
      </div>
    </section>
  );
}
