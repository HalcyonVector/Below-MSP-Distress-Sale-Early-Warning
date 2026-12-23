import {useEffect, useMemo, useState} from 'react';
import {loadOutlines, type MapDistrict, type Outlines, type SiteData} from '../lib/data';
import {crore, int, pct, stateName, titleCase} from '../lib/format';

const STEPS = [0.1, 0.25, 0.5, 0.75];
const LABELS = ['Under 10%', '10 to 25%', '25 to 50%', '50 to 75%', '75% or more'];
const shade = (share: number | null) => {
  if (share == null) return 'district district--unweighed';
  const step = STEPS.filter((s) => share >= s).length;
  return `district district--${step}`;
};
const label = (d: MapDistrict) => `${d.names.map(titleCase).join(' and ')}, ${stateName(d.state)}`;

export function DistrictMap({data}: {data: SiteData}) {
  const sheet = data.outlines;
  const map = data.map;
  const [active, setActive] = useState<MapDistrict | null>(null);
  const [districts, setDistricts] = useState<Outlines['districts']>([]);
  const [hasFailed, setHasFailed] = useState(false);
  useEffect(() => {
    loadOutlines().then((outlines) => setDistricts(outlines.districts), () => setHasFailed(true));
  }, []);
  const byIndex = useMemo(() => new Map((map?.districts ?? []).map((d) => [d.i, d])), [map]);
  const ranked = useMemo(() => [...(map?.districts ?? [])]
    .sort((a, b) => (b.shortfall_crore ?? 0) - (a.shortfall_crore ?? 0)).slice(0, 10), [map]);
  if (!sheet || !map) return null;

  const total = data.live.headline.shortfall_crore ?? 0;
  const topShare = total ? ranked.reduce((s, d) => s + (d.shortfall_crore ?? 0), 0) / total : null;
  const states = new Map<string, number>();
  for (const d of ranked) states.set(d.state, (states.get(d.state) ?? 0) + 1);
  const [leadState, leadCount] = [...states.entries()].sort((a, b) => b[1] - a[1])[0] ?? ['', 0];
  const maxGap = ranked[0]?.shortfall_crore ?? 1;
  const reported = map.districts.length;

  return (
    <section className="band survey" id="map" aria-labelledby="map-title">
      <div className="wrap survey__grid">
        <figure className="survey__sheet" aria-labelledby="map-caption">
          <svg viewBox={`0 0 ${sheet.width} ${sheet.height}`} role="img"
            aria-label={`Map of India's districts shaded by the share of mandi arrivals sold below MSP. ${reported} districts reported quotes; the rest are left unshaded.`}
            onPointerLeave={() => setActive(null)}>
            {districts.map((o, i) => {
              const d = byIndex.get(i);
              return (
                <path key={i} d={o.d} className={d ? shade(d.share) : 'district district--none'}
                  onPointerEnter={d ? () => setActive(d) : undefined}
                  data-active={d && d === active ? '' : undefined} />
              );
            })}
          </svg>
          <p className="survey__readout small num" aria-live="polite">
            {active
              ? `${label(active)}: ${pct(active.share)} of ${int(active.arrivals_qtl)} quintals below MSP, ${crore(active.shortfall_crore)}, ${active.mandis} ${active.mandis === 1 ? 'mandi' : 'mandis'}.`
              : hasFailed ? 'The map outlines did not load. Reload the page to try again.' : 'Point at a district to read it.'}
          </p>
          <figcaption id="map-caption" className="survey__legend xsmall">
            <span className="survey__legend-title">Share of arrivals sold below MSP</span>
            <span className="survey__keys">
              {LABELS.map((l, i) => (
                <span key={l}><span className={`key district--${i}`} aria-hidden="true" />{l}</span>
              ))}
              <span><span className="key district--none" aria-hidden="true" />No quote in the window</span>
            </span>
            <span>District outlines: geoBoundaries, 2021. Districts formed since are drawn inside their parent.</span>
          </figcaption>
        </figure>
        <div className="survey__side">
          <div className="head">
            <h2 className="h2" id="map-title">
              Ten districts hold {pct(topShare, 0)} of the gap, {leadCount} of them in {stateName(leadState)}
            </h2>
            <p className="body muted">
              {reported} districts sent quotes on these days. The gap is the rupees farmers would have received
              had every quintal sold below MSP fetched the MSP.
            </p>
          </div>
          <ol className="gaplist">
            {ranked.map((d) => (
              <li key={d.i} className="gaplist__row" data-active={d === active ? '' : undefined}
                onPointerEnter={() => setActive(d)} onPointerLeave={() => setActive(null)}>
                <span className="gaplist__name">{d.names.map(titleCase).join(' and ')}
                  <span className="xsmall muted"> {stateName(d.state)}</span></span>
                <span className="gaplist__value num">{crore(d.shortfall_crore)}
                  <span className="xsmall muted"> {pct(d.share, 0)} below</span></span>
                <span className="gaplist__bar" aria-hidden="true">
                  <span style={{transform: `scaleX(${(d.shortfall_crore ?? 0) / maxGap})`}} />
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
