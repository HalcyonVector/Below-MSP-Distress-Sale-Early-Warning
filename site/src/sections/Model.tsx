import {useState} from 'react';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import type {GeneralMetric, SiteData} from '../lib/data';
import {int, pct, two} from '../lib/format';

const LIVE_METHOD: Record<number, string> = {7: 'crossing_lightgbm', 14: 'crossing_blend'};
const ORDER = ['persistence', 'headroom', 'general_lightgbm', 'crossing_logistic', 'crossing_lightgbm', 'crossing_blend'];

function Calibration({rows}: {rows: GeneralMetric[]}) {
  const size = 320;
  const pad = 36;
  const s = (v: number) => pad + v * (size - pad * 2);
  const model = rows.find((r) => r.model === 'lightgbm');
  const logistic = rows.find((r) => r.model === 'logistic');
  if (!model) return null;
  const path = (m: GeneralMetric) => m.calibration.map((b, i) => `${i ? 'L' : 'M'}${s(b.p)} ${size - s(b.observed)}`).join(' ');
  return (
    <figure className="bench bench--cal">
      <svg viewBox={`0 0 ${size} ${size}`} role="img"
        aria-label={`Reliability of LightGBM below-MSP probabilities at ${model.horizon} days. ${model.calibration.map((b) => `forecast ${pct(b.p, 0)}, observed ${pct(b.observed, 0)} over ${b.count} cases`).join('; ')}.`}>
        {[0, 0.25, 0.5, 0.75, 1].map((t) => (
          <g key={t}>
            <line className="bench__grid" x1={s(0)} x2={s(1)} y1={size - s(t)} y2={size - s(t)} />
            <text x={s(0) - 6} y={size - s(t) + 4} textAnchor="end">{Math.round(t * 100)}</text>
            <text x={s(t)} y={size - pad + 18} textAnchor="middle">{Math.round(t * 100)}</text>
          </g>
        ))}
        <line className="bench__cal-ideal" x1={s(0)} y1={size - s(0)} x2={s(1)} y2={size - s(1)} />
        {logistic && <path className="bench__cal-base" d={path(logistic)} />}
        {logistic?.calibration.map((b) => <circle key={`l${b.lower}`} className="bench__cal-base-dot" cx={s(b.p)} cy={size - s(b.observed)} r={3} />)}
        <path className="bench__cal-line" d={path(model)} />
        {model.calibration.map((b) => <circle key={b.lower} className="bench__cal-dot" cx={s(b.p)} cy={size - s(b.observed)} r={4} />)}
      </svg>
      <figcaption className="small muted figure-caption">
        <span className="swatch swatch--below" aria-hidden="true" />LightGBM and
        <span className="swatch swatch--above" aria-hidden="true" style={{marginLeft: 'var(--space-xs)'}} />logistic,
        forecast probability (across) against the observed below-MSP rate (up), in percent, {model.horizon} days ahead.
        The diagonal is perfect calibration.
      </figcaption>
    </figure>
  );
}

export function Model({data}: {data: SiteData}) {
  const model = data.model;
  const [horizon, setHorizon] = useState('7');
  const [budget, setBudget] = useState('0.1');
  if (!model.crossings || !model.general) return null;
  const h = Number(horizon);
  const b = Number(budget);
  const rows = ORDER.map((m) => model.crossings!.find((r) => r.model === m && r.horizon === h)).filter(Boolean) as NonNullable<typeof model.crossings>;
  const recall = (m: string, hh = h, bb = b) =>
    model.crossings!.find((r) => r.model === m && r.horizon === hh)?.budgets.find((x) => x.fraction === bb);
  const live = recall(LIVE_METHOD[7], 7, 0.1);
  const base = recall('persistence', 7, 0.1);
  const general = model.general.filter((r) => r.horizon === h);
  const best = (key: 'auroc' | 'pr_auc' | 'brier' | 'gap_mae', low: boolean) => {
    const values = general.map((r) => r[key]).filter((v): v is number => v != null);
    return low ? Math.min(...values) : Math.max(...values);
  };
  const W = 640;
  const LABEL = 190;
  const BAR = 22;
  const GAP = 14;
  const H = rows.length * (BAR + GAP) + 30;
  const sx = (v: number) => LABEL + v * (W - LABEL - 60);
  const first = rows[0];

  return (
    <section className="band" id="model" aria-labelledby="model-title">
      <div className="wrap">
        <div className="head">
          <h2 className="h2" id="model-title">
            One alert in ten catches {pct(live?.recall ?? null, 0)} of new drops a week out
          </h2>
          <p className="body muted">
            Persistence, the obvious baseline, catches {pct(base?.recall ?? null, 0)} at the same budget. Every
            method was trained only on seasons before the one it forecast, then scored on exact target days
            with a {model.lag_days}-day reporting lag, {model.window ? `${model.window[0].slice(0, 4)} to ${model.window[1].slice(0, 4)}` : ''}.
          </p>
        </div>
        <div className="bench-grid">
          <figure className="bench">
            <div className="controls">
              <SegmentedControl label="Forecast horizon" value={horizon} onChange={setHorizon}>
                <SegmentedControlItem value="7" label="7 days" />
                <SegmentedControlItem value="14" label="14 days" />
              </SegmentedControl>
              <SegmentedControl label="Daily alert budget" value={budget} onChange={setBudget}>
                <SegmentedControlItem value="0.1" label="Alert 10% of mandis" />
                <SegmentedControlItem value="0.2" label="Alert 20%" />
              </SegmentedControl>
            </div>
            <div className="chart-scroll" tabIndex={0} aria-label="Recall chart, scrolls sideways on small screens">
            <svg viewBox={`0 0 ${W} ${H}`} role="img"
              aria-label={`Share of new below-MSP crossings caught at a ${pct(b, 0)} daily alert budget, ${h} days ahead. ${rows.map((r) => `${r.label}: ${pct(recall(r.model)?.recall ?? null, 0)}`).join(', ')}.`}>
              {[0, 0.25, 0.5, 0.75].map((t) => (
                <g key={t}>
                  <line className="bench__grid" x1={sx(t)} x2={sx(t)} y1={0} y2={H - 26} />
                  <text x={sx(t)} y={H - 8} textAnchor="middle">{Math.round(t * 100)}%</text>
                </g>
              ))}
              {rows.map((r, i) => {
                const v = recall(r.model)?.recall ?? 0;
                const y = i * (BAR + GAP);
                const lead = r.model === LIVE_METHOD[h];
                return (
                  <g key={r.model}>
                    <text className="bench__label" x={0} y={y + BAR / 2 + 5}>{r.label}{lead ? ', live' : ''}</text>
                    <rect className={lead ? 'bench__bar bench__bar--lead' : 'bench__bar'} x={sx(0)} y={y}
                      width={sx(1) - sx(0)} height={BAR} rx={2}
                      style={{transform: `scaleX(${Math.max(0.002, v)})`}} />
                    <text className="bench__value" x={sx(v) + 8} y={y + BAR / 2 + 5}>{pct(v, 0)}</text>
                  </g>
                );
              })}
            </svg>
            </div>
            <figcaption className="small muted figure-caption">
              Recall of crossings: of {int(first.crossings)} cases where a mandi at or above MSP fell below it on the
              target day, the share each method had flagged that day, {int(first.observed)} verified cases.
            </figcaption>
          </figure>
          <Calibration rows={general} />
        </div>

        <div className="metrics-wrap">
          <table className="metrics">
            <caption className="sr-only">Below-MSP forecasts on all mandi-crop pairs, {h} days ahead</caption>
            <thead>
              <tr>
                <th scope="col">All pairs, {h} days ahead</th>
                <th scope="col">Cases</th>
                <th scope="col">AUROC, higher is better</th>
                <th scope="col">PR-AUC, higher</th>
                <th scope="col">Brier, lower</th>
                <th scope="col">Gap error, ₹/qtl, lower</th>
              </tr>
            </thead>
            <tbody>
              {general.map((r) => (
                <tr key={r.model}>
                  <td>{r.label}</td>
                  <td className="num">{int(r.n)}</td>
                  <td className={`num ${r.auroc === best('auroc', false) ? 'is-best' : ''}`}>{two(r.auroc)}</td>
                  <td className={`num ${r.pr_auc === best('pr_auc', false) ? 'is-best' : ''}`}>{two(r.pr_auc)}</td>
                  <td className={`num ${r.brier === best('brier', true) ? 'is-best' : ''}`}>{r.brier?.toFixed(3)}</td>
                  <td className={`num ${r.gap_mae === best('gap_mae', true) ? 'is-best' : ''}`}>{two(r.gap_mae)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small muted figure-caption body">
          Across every pair, including those already below MSP, persistence keeps the lowest Brier score and gap
          error: a mandi below MSP today usually stays there. The models earn their place on ranking, and on the
          harder question of which mandis are about to cross. Gold marks the best value in each column.
        </p>
      </div>
    </section>
  );
}
