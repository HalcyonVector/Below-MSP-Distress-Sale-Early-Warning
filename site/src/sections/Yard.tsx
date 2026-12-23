import {useMemo, useState} from 'react';
import type {SiteData, Pair} from '../lib/data';
import {cropName, crore, int, pct, rupees, stateName} from '../lib/format';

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

export function Yard({data}: {data: SiteData}) {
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
  const heights = lanes.map((l) => Math.max(MIN_LANE, l.max * dot * 0.87 + 10));
  const tops = heights.map((_, i) => heights.slice(0, i).reduce((a, h) => a + h + GAP, 0));
  const H = heights.reduce((a, h) => a + h + GAP, 0) + 10;
  const TOP = 30;
  const mspX = x(1);
  const ticks = [0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];

  function readout(lane: Lane, event: React.PointerEvent<SVGGElement>) {
    const svg = event.currentTarget.ownerSVGElement!;
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const local = point.matrixTransform(event.currentTarget.getScreenCTM()!.inverse());
    const lane_h = heights[lanes.indexOf(lane)];
    const bin = Math.floor((local.x - LEFT) / colW);
    const col = Math.max(0, Math.min(PER - 1, Math.floor((local.x - LEFT - bin * colW) / dot)));
    const row = Math.floor((lane_h - local.y) / (dot * 0.87));
    const hit = lane.bins[bin]?.[row * PER + col];
    setActive(hit ?? null);
  }

  return (
    <section className="band yard" id="floor" aria-labelledby="floor-title">
      <div className="wrap">
        <div className="head">
          <h2 className="h2" id="floor-title">Every quote, heaped on the auction floor</h2>
          <p className="body muted">
            Each grain is one mandi&rsquo;s latest quote for one crop, laid out by its price as a share of MSP.
            Left of the painted line, the farmer was paid less than the support price.
          </p>
        </div>
        <figure className="floor" aria-labelledby="floor-caption">
          <div className="chart-scroll" tabIndex={0} aria-label="Dot plot, scrolls sideways on small screens">
          <svg viewBox={`0 ${-TOP} ${W} ${H + TOP}`} role="img"
            aria-label={`Dot plot of ${live.pairs.length} mandi-crop quotes by price as a share of MSP. ${lanes
              .map((l) => `${cropName(l.crop)}: ${l.below} of ${l.total} below MSP`).join('. ')}.`}
            className="pour">
            <defs>
              <linearGradient id="tarp-sheen" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="var(--mandi-tarp-fold)" />
                <stop offset="45%" stopColor="var(--mandi-tarp)" />
                <stop offset="100%" stopColor="var(--mandi-tarp-deep)" />
              </linearGradient>
              <radialGradient id="grain-gold" cx="35%" cy="30%" r="75%">
                <stop offset="0%" stopColor="var(--mandi-thread)" />
                <stop offset="100%" stopColor="var(--mandi-grain-soft)" />
              </radialGradient>
              <radialGradient id="grain-red" cx="35%" cy="30%" r="75%">
                <stop offset="0%" stopColor="var(--mandi-below)" />
                <stop offset="100%" stopColor="var(--mandi-below-deep)" />
              </radialGradient>
            </defs>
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
                  <rect className="tarp" x={LEFT - 10} y={-6} width={plotW + 20} height={LANE + 12} rx={4} />
                  <path className="tarp__fold" d={`M${LEFT + plotW * 0.25} -6 V${LANE + 6} M${LEFT + plotW * 0.5} -6 V${LANE + 6} M${LEFT + plotW * 0.75} -6 V${LANE + 6} M${LEFT - 10} ${LANE / 2} H${LEFT + plotW + 10}`} />
                  {[LEFT - 3, LEFT + plotW * 0.5, LEFT + plotW + 3].flatMap((gx) => [
                    <circle key={`t${gx}`} className="tarp__eyelet" cx={gx} cy={1} r={2.6} />,
                    <circle key={`b${gx}`} className="tarp__eyelet" cx={gx} cy={LANE - 1} r={2.6} />,
                  ])}
                  {lane.bins.map((bin, bi) =>
                    bin.map((p, si) => {
                      const row = Math.floor(si / PER);
                      const seed = Math.sin((bi + 1) * 12.9898 + si * 78.233) * 43758.5453;
                      const jitter = (seed - Math.floor(seed) - 0.5) * dot * 0.35;
                      const cx = LEFT + bi * colW + (si % PER) * dot + dot / 2 + (row % 2 ? dot / 2 : 0) + jitter;
                      const cy = LANE - row * dot * 0.87 - dot / 2;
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
                    <text className="floor__lane-meta" x={mspX + colW * 3 + 10} y={Math.max(30, LANE - Math.ceil(lane.bins[AT_MSP].length / PER) * dot + 12)}>
                      {lane.bins[AT_MSP].length} quotes within 1% above MSP
                    </text>
                  )}
                  {lane.under > 0 && (
                    <text className="floor__lane-meta" x={LEFT + 4} y={12}>{lane.under} under 70%</text>
                  )}
                </g>
              );
            })}
            <line className="floor__msp-shadow" x1={mspX + 2} x2={mspX + 2} y1={-14} y2={H - 22} />
            <line className="floor__msp" x1={mspX} x2={mspX} y1={-14} y2={H - 24} />
            <text className="floor__msp-label" x={mspX + 8} y={-18}>MSP line</text>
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
    </section>
  );
}
