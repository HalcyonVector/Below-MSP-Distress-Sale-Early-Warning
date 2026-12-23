import {useMemo, useState} from 'react';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import type {SiteData, Warning} from '../lib/data';
import {cropName, int, longDate, one, pct, rupees, stateName, shortDate} from '../lib/format';

const TOP = 12;

function Histogram({rows}: {rows: Warning[]}) {
  const width = 520;
  const height = 150;
  const edges = [0, 0.01, 0.02, 0.03, 0.05, 0.075, 0.1, 0.15, 1];
  const counts = edges.slice(0, -1).map((lo, i) => rows.filter((r) => r.p >= lo && r.p < edges[i + 1]).length);
  const max = Math.max(...counts, 1);
  const barW = (width - 20) / counts.length;
  const label = (lo: number, hi: number) => hi === 1 ? `${Math.round(lo * 100)}%+` : `${+(lo * 100).toFixed(1)}`;
  return (
    <figure className="histo">
      <svg viewBox={`0 0 ${width} ${height + 28}`} role="img"
        aria-label={`Crossing probabilities for ${rows.length} mandi-crop pairs now at or above MSP. ${counts.map((c, i) => `${c} between ${label(edges[i], edges[i + 1])} and ${Math.round(edges[i + 1] * 1000) / 10} percent`).join(', ')}.`}>
        {counts.map((c, i) => {
          const h = (c / max) * (height - 20);
          return (
            <g key={i}>
              <rect className={edges[i] >= 0.05 ? 'histo__hot' : undefined} x={10 + i * barW + 2} y={height - h}
                width={barW - 4} height={h} rx={1} />
              <text x={10 + i * barW + barW / 2} y={height - h - 6} textAnchor="middle">{c}</text>
              <text x={10 + i * barW + barW / 2} y={height + 18} textAnchor="middle">{label(edges[i], edges[i + 1])}</text>
            </g>
          );
        })}
      </svg>
      <figcaption className="small muted figure-caption">
        Pairs by crossing probability, in percent. Vermilion bars are 5% and up.
      </figcaption>
    </figure>
  );
}

export function Warnings({data}: {data: SiteData}) {
  const live = data.live;
  const [horizon, setHorizon] = useState('7');
  const [view, setView] = useState<'cross' | 'stay'>('cross');
  const h = Number(horizon);
  const rows = useMemo(() => live.warnings.filter((w) => w.horizon === h), [live.warnings, h]);
  const atRisk = rows.filter((w) => !w.below_now);
  const staying = rows.filter((w) => w.below_now);
  const expected = atRisk.reduce((s, w) => s + w.p, 0);
  const model = live.warning_models.find((m) => m.horizon === h && m.model !== 'persistence');
  const target = rows[0]?.target;
  const list = view === 'cross'
    ? [...atRisk].sort((a, b) => b.p - a.p).slice(0, TOP)
    : [...staying].sort((a, b) => b.gap_now - a.gap_now).slice(0, TOP);
  const maxP = Math.max(...list.map((w) => w.p), 0.01);
  const maxGap = Math.max(...list.map((w) => w.gap_now), 1);
  const skill = live.warning_skill.find((s) => s.horizon === h);
  const receipt = live.receipt;

  return (
    <section className="band" id="warnings" aria-labelledby="warnings-title">
      <div className="wrap">
        <div className="notice">
        <div className="split">
          <div className="head">
            <h2 className="h2" id="warnings-title">
              About {Math.round(expected)} of {int(atRisk.length)} mandi quotes could slip below MSP by {target ? longDate(target) : 'the target day'}
            </h2>
            <p className="body muted">
              The {h}-day forecast scores every mandi-crop pair whose latest quote is at or above MSP with
              {model ? ` ${model.label}` : ' the crossing model'}, trained on {int(atRisk[0]?.training_rows ?? 0)} earlier
              cases. The sum of those probabilities is the expected number of new drops. Pairs already below
              MSP carry their status forward.
            </p>
            <Histogram rows={atRisk} />
          </div>
          <div>
            <div className="controls">
              <SegmentedControl label="Forecast horizon" value={horizon} onChange={setHorizon}>
                <SegmentedControlItem value="7" label="7 days" />
                <SegmentedControlItem value="14" label="14 days" />
              </SegmentedControl>
              <SegmentedControl label="Warning type" value={view} onChange={(v) => setView(v as 'cross' | 'stay')}>
                <SegmentedControlItem value="cross" label={`Could cross, ${int(atRisk.length)}`} />
                <SegmentedControlItem value="stay" label={`Already below, ${int(staying.length)}`} />
              </SegmentedControl>
            </div>
            <ol className="warnlist" key={`${h}-${view}`} aria-label={view === 'cross' ? 'Highest crossing probabilities' : 'Largest current gaps below MSP'}>
              {list.map((w, i) => {
                const value = view === 'cross' ? w.p / maxP : w.gap_now / maxGap;
                return (
                  <li className="warn" key={`${w.id}|${w.crop}`} style={{'--i': i} as React.CSSProperties}>
                    <span>
                      <span className="warn__name">{w.name}</span><br />
                      <span className="xsmall muted">{cropName(w.crop)}, MSP {rupees(w.msp)}</span>
                    </span>
                    <span className="warn__where small muted">{stateName(w.district)}, {stateName(w.state)}</span>
                    <span className="warn__bar" aria-hidden="true">
                      <svg viewBox="0 0 100 12" preserveAspectRatio="none">
                        <rect className="warn__track" x={0} y={0} width={100} height={12} />
                        <rect className={view === 'cross' ? 'warn__fill' : 'warn__fill warn__fill--stay'} x={0} y={0}
                          width={Math.max(1, value * 100)} height={12} />
                      </svg>
                    </span>
                    <span className="warn__p num">
                      {view === 'cross' ? pct(w.p) : rupees(w.gap_now)}
                      <span className="sr-only">{view === 'cross' ? ' chance below MSP' : ' a quintal below MSP now'}</span>
                    </span>
                  </li>
                );
              })}
            </ol>
            <p className="small muted figure-caption">
              {view === 'cross'
                ? `Bars are scaled to the top probability, ${pct(maxP)}.`
                : 'Bars are scaled to the largest current gap. These pairs keep a probability of one under persistence.'}
            </p>
            {receipt && (
              <div className="slip" translate="no">
                <div className="slip__head">
                  <span className="slip__title" translate="yes">Warning receipt</span>
                  <span className="slip__stamp" translate="yes" aria-hidden="true">Sealed {shortDate(receipt.issued_on)}</span>
                </div>
                <dl className="slip__rows">
                  <div><dt translate="yes">Issued</dt><dd>{longDate(receipt.issued_on)}</dd></div>
                  <div><dt translate="yes">Forecasts</dt><dd>{int(receipt.predictions)}</dd></div>
                  <div><dt translate="yes">Training from</dt><dd>{longDate(receipt.training_start)}</dd></div>
                  {skill && <div><dt translate="yes">Awaiting outcome</dt><dd>{int(skill.pending)}</dd></div>}
                </dl>
                <p className="slip__note" translate="yes">
                  SHA-256 of the canonical batch, published before any outcome. Outcomes lock three days after the target day.
                </p>
                <p className="slip__hash">{receipt.sha256}</p>
              </div>
            )}
          </div>
        </div>
        </div>
      </div>
    </section>
  );
}
