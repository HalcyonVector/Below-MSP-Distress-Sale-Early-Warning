import {useMemo, useState} from 'react';
import type {SiteData, Pair} from '../lib/data';
import {cropName, crore, dayRange, int, pct, rupees, stateName} from '../lib/format';

const LO = 0.7;
const HI = 1.5;
const STEP = 0.01;
const PER = 2; // grains side by side in one price step
const BINS = Math.round((HI - LO) / STEP);
const AT_MSP = Math.round((1 - LO) / STEP);
const W = 1200;
const LEFT = 150;
const RIGHT = 20;
const GAP = 30;
const MIN_LANE = 84;

type Lane = {crop: string; bins: Pair[][]; max: number; below: number; total: number; under: number; over: number};

function binOf(ratio: number) {
  return Math.floor((ratio - LO) / STEP + 1e-9);
}

export function Hero({data}: {data: SiteData}) {
  const live = data.live;
  const [active, setActive] = useState<Pair | null>(null);
  const lanes = useMemo<Lane[]>(() => {
    const order = live.crops.map((c) => c.crop);
    return order.map((crop) => {
      const bins: Pair[][] = Array.from({length: BINS}, () => []);
      const pairs = live.pairs.filter((p) => p.crop === crop);
      let under = 0;
      let over = 0;
      for (const p of pairs) {
        const i = binOf(p.ratio);
        if (i < 0) under++;
        else if (i >= BINS) over++;
        else bins[i].push(p);
      }
      for (const b of bins) b.sort((a, z) => (z.arrivals ?? 0) - (a.arrivals ?? 0));
      return {crop, bins, max: Math.max(...bins.map((b) => Math.ceil(b.length / PER))),
        below: pairs.filter((p) => p.ratio < 1).length, total: pairs.length, under, over};
    });
  }, [live]);

  const plotW = W - LEFT - RIGHT;
  const colW = plotW / BINS;
  const dot = colW / PER;
  const r = dot / 2 - 0.45;
  const x = (ratio: number) => LEFT + ((ratio - LO) / (HI - LO)) * plotW;
  const heights = lanes.map((l) => Math.max(MIN_LANE, l.max * dot + 6));
  const tops = heights.map((_, i) => heights.slice(0, i).reduce((a, h) => a + h + GAP, 0));
  const H = heights.reduce((a, h) => a + h + GAP, 0) + 10;
  const mspX = x(1);
  const share = live.headline.share ?? 0;
  const pctWhole = Math.round(share * 100);
  const [first, last] = live.window_days;
  const ticks = [0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];

  function readout(lane: Lane, event: React.PointerEvent<SVGGElement>) {
    const svg = event.currentTarget.ownerSVGElement!;
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const local = point.matrixTransform(event.currentTarget.getScreenCTM()!.inverse());
    const lane_h = heights[lanes.indexOf(lane)];
    const bin = Math.floor((local.x - LEFT) / colW);
    const col = Math.floor((local.x - LEFT - bin * colW) / dot);
    const row = Math.floor((lane_h - local.y) / dot);
    const hit = lane.bins[bin]?.[row * PER + col];
    setActive(hit ?? null);
  }

  return (
    <header className="hero band" id="top">
      <div className="wrap">
        <div className="hero__grid">
          <div className="hero__text">
            <h1 className="display">{pctWhole}% of mandi grain sold below MSP</h1>
            <p className="lede muted">
              Arrival-weighted Agmarknet quotes from {int(live.mandis)} mandis in {live.states} states,{' '}
              {dayRange(first, last)}.
            </p>
            <div className="hero__actions">
              <a className="button" href="#warnings">See the 7-day warnings</a>
              <a className="textlink" href="#ledger">Find a mandi</a>
            </div>
          </div>
          <dl className="ticket" aria-label="Headline estimates">
            <div className="ticket__row">
              <dt>Estimated shortfall to farmers</dt>
              <dd className="ticket__value ticket__value--below num">{crore(live.headline.shortfall_crore)}</dd>
            </div>
            <div className="ticket__row">
              <dt>Quintals sold below MSP</dt>
              <dd className="ticket__value num">{int(live.headline.below_arrivals_qtl)}</dd>
            </div>
            <div className="ticket__row">
              <dt>Latest report day, arrivals matched</dt>
              <dd className="num">
                {dayRange(last, last)}, {pct(live.national_daily.at(-1)?.arrival_match_rate ?? null, 0)}
              </dd>
            </div>
          </dl>
        </div>

        <figure className="floor" aria-labelledby="floor-caption">
          <div className="chart-scroll" tabIndex={0} aria-label="Dot plot, scrolls sideways on small screens">
          <svg viewBox={`0 0 ${W} ${H}`} role="img"
            aria-label={`Dot plot of ${live.pairs.length} mandi-crop quotes by price as a share of MSP. ${lanes
              .map((l) => `${cropName(l.crop)}: ${l.below} of ${l.total} below MSP`).join('. ')}.`}
            className="pour">
            <rect className="floor__zone" x={LEFT} y={0} width={mspX - LEFT} height={H - 30} />
            {lanes.map((lane, li) => {
              const top = tops[li];
              const LANE = heights[li];
              const totals = live.crops.find((c) => c.crop === lane.crop)!;
              return (
                <g key={lane.crop} transform={`translate(0 ${top})`}
                  onPointerMove={(e) => readout(lane, e)} onPointerLeave={() => setActive(null)}>
                  <text className="floor__lane-label" x={0} y={LANE - 44}>{cropName(lane.crop)}</text>
                  <text className="floor__lane-meta" x={0} y={LANE - 24}>{pct(totals.share)} of arrivals</text>
                  <text className="floor__lane-meta" x={0} y={LANE - 6}>{crore(totals.shortfall_crore)}</text>
                  <rect x={LEFT} y={0} width={plotW} height={LANE} fill="transparent" />
                  {lane.bins.map((bin, bi) =>
                    bin.map((p, si) => {
                      const cx = LEFT + bi * colW + (si % PER) * dot + dot / 2;
                      const cy = LANE - Math.floor(si / PER) * dot - dot / 2;
                      const center = LO + (bi + 0.5) * STEP;
                      const delay = Math.min(720, Math.abs(center - 1) * 1100 + Math.floor(si / PER) * 5);
                      const cls = p === active ? 'grain grain--active' : p.ratio < 1 ? 'grain grain--below' : 'grain';
                      return <circle key={p.id} className={cls} cx={cx} cy={cy} r={r}
                        style={{'--d': Math.round(delay)} as React.CSSProperties} />;
                    }),
                  )}
                  <line x1={LEFT} x2={W - RIGHT} y1={LANE + 0.5} y2={LANE + 0.5} stroke="var(--mandi-rule)" />
                  {lane.over > 0 && (
                    <text className="floor__lane-meta" x={W - RIGHT} y={12} textAnchor="end">
                      {lane.over} more at 150% or above
                    </text>
                  )}
                  {lane.bins[AT_MSP].length > 1.5 * Math.max(...lane.bins.filter((_, i) => i !== AT_MSP).map((b) => b.length)) && (
                    <text className="floor__lane-meta" x={mspX + colW * 2 + 6} y={LANE - Math.ceil(lane.bins[AT_MSP].length / PER) * dot + 12}>
                      {lane.bins[AT_MSP].length} quotes within 1% above MSP
                    </text>
                  )}
                  {lane.under > 0 && (
                    <text className="floor__lane-meta" x={LEFT + 4} y={12}>{lane.under} under 70%</text>
                  )}
                </g>
              );
            })}
            <line className="floor__msp" x1={mspX} x2={mspX} y1={-8} y2={H - 24} />
            <text className="floor__msp-label" x={mspX + 8} y={6}>MSP</text>
            <g className="floor__axis" transform={`translate(0 ${H - 6})`}>
              {ticks.map((t) => (
                <text key={t} x={x(t)} textAnchor="middle">
                  {`${Math.round(t * 100)}%`}
                </text>
              ))}
            </g>
          </svg>
          </div>
          <p className="floor__readout small num" aria-live="polite">
            {active
              ? `${active.name}, ${stateName(active.district)}, ${stateName(active.state)}: ${cropName(active.crop)} at ${rupees(active.modal)} a quintal against an MSP of ${rupees(active.msp)}, ${int(active.arrivals)} quintals on ${active.day}.`
              : 'Point at a grain to read the mandi.'}
          </p>
          <figcaption id="floor-caption" className="floor__legend small muted">
            <span><span className="swatch swatch--below" aria-hidden="true" />Modal price below MSP</span>
            <span><span className="swatch swatch--above" aria-hidden="true" />At or above MSP</span>
            <span>Each grain is one mandi and crop, its latest quote as a share of that crop’s MSP.</span>
          </figcaption>
        </figure>
      </div>
    </header>
  );
}
