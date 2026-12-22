import {useDeferredValue, useEffect, useMemo, useState} from 'react';
import {Theme} from '@astryxdesign/core/theme';
import {Table, proportional} from '@astryxdesign/core/Table';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Selector} from '@astryxdesign/core/Selector';
import {SegmentedControl, SegmentedControlItem} from '@astryxdesign/core/SegmentedControl';
import {mandiTheme} from '../theme';
import type {Pair, SiteData} from '../lib/data';
import {cropName, int, pct, rupees, shortDate, stateName} from '../lib/format';

const PAGE = 25;
const GAP_SCALE = 0.35; // the bar spans plus or minus 35% of MSP

function GapBar({ratio}: {ratio: number}) {
  const delta = Math.max(-GAP_SCALE, Math.min(GAP_SCALE, ratio - 1));
  const half = 60;
  const w = (Math.abs(delta) / GAP_SCALE) * half;
  return (
    <svg className="gapbar" viewBox="0 0 120 14" aria-hidden="true">
      {delta < 0
        ? <rect className="gapbar__below" x={half - w} y={2} width={w} height={10} />
        : <rect className="gapbar__above" x={half} y={2} width={w} height={10} />}
      <line className="gapbar__axis" x1={half} x2={half} y1={0} y2={14} />
    </svg>
  );
}

type Sort = 'gap' | 'arrivals' | 'name';

export function Ledger({data}: {data: SiteData}) {
  const pairs = data.live.pairs;
  const initial = new URLSearchParams(window.location.search);
  const [crop, setCrop] = useState(initial.get('crop') ?? 'all');
  const [state, setState] = useState<string | null>(initial.get('state'));
  const [query, setQuery] = useState(initial.get('q') ?? '');
  const [sort, setSort] = useState<Sort>('gap');
  const [shown, setShown] = useState(PAGE);
  const deferredQuery = useDeferredValue(query);
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const set = (k: string, v: string | null) => (v ? params.set(k, v) : params.delete(k));
    set('crop', crop === 'all' ? null : crop);
    set('state', state);
    set('q', deferredQuery.trim() || null);
    const search = params.toString();
    window.history.replaceState(null, '', `${window.location.pathname}${search ? `?${search}` : ''}${window.location.hash}`);
  }, [crop, state, deferredQuery]);

  const stateOptions = useMemo(() => [...new Set(pairs.map((p) => p.state))].sort()
    .map((s) => ({value: s, label: stateName(s)})), [pairs]);

  const rows = useMemo(() => {
    const q = deferredQuery.trim().toLowerCase();
    const filtered = pairs.filter((p) =>
      (crop === 'all' || p.crop === crop) && (!state || p.state === state)
      && (!q || p.name.toLowerCase().includes(q) || p.district.includes(q.replace(/ /g, '_'))));
    const sorted = [...filtered];
    if (sort === 'gap') sorted.sort((a, b) => a.ratio - b.ratio);
    if (sort === 'arrivals') sorted.sort((a, b) => (b.arrivals ?? 0) - (a.arrivals ?? 0));
    if (sort === 'name') sorted.sort((a, b) => a.name.localeCompare(b.name));
    return sorted;
  }, [pairs, crop, state, deferredQuery, sort]);

  const visible = rows.slice(0, shown);
  const below = rows.filter((r) => r.ratio < 1).length;

  const columns = [
    {key: 'name', header: 'Mandi', width: proportional(3, {minWidth: 180}),
      renderCell: (p: Pair) => (
        <span><strong>{p.name}</strong><br /><span className="xsmall muted">{stateName(p.district)}, {stateName(p.state)}</span></span>
      )},
    {key: 'crop', header: 'Crop', width: proportional(1, {minWidth: 70}), renderCell: (p: Pair) => cropName(p.crop)},
    {key: 'modal', header: 'Modal, ₹/qtl', align: 'end' as const, width: proportional(1.2, {minWidth: 96}),
      renderCell: (p: Pair) => <span className="num">{rupees(p.modal)}</span>},
    {key: 'msp', header: 'MSP, ₹/qtl', align: 'end' as const, width: proportional(1.2, {minWidth: 90}),
      renderCell: (p: Pair) => <span className="num">{rupees(p.msp)}</span>},
    {key: 'ratio', header: 'Against MSP', width: proportional(1.8, {minWidth: 190}),
      renderCell: (p: Pair) => (
        <span style={{display: 'inline-flex', gap: 'var(--space-xs)', alignItems: 'center'}}>
          <GapBar ratio={p.ratio} />
          <span className="num small">{p.ratio < 1 ? '−' : '+'}{pct(Math.abs(p.ratio - 1), 0)}</span>
        </span>
      )},
    {key: 'arrivals', header: 'Arrivals, qtl', align: 'end' as const, width: proportional(1.2, {minWidth: 90}),
      renderCell: (p: Pair) => <span className="num">{p.arrivals == null ? 'Not reported' : int(p.arrivals)}</span>},
    {key: 'day', header: 'Reported', width: proportional(1.3, {minWidth: 120}),
      renderCell: (p: Pair) => (
        <span className="num">{shortDate(p.day)}<br />
          <span className="xsmall muted">{p.grade === 'unreported' ? 'Grade not stated' : `Grade ${p.grade}`}</span>
        </span>
      )},
  ];

  return (
    <Theme theme={mandiTheme} mode="light">
      <section className="band khata-band" id="ledger" aria-labelledby="ledger-title">
        <div className="wrap">
          <div className="khata">
          <div className="khata__cover" aria-hidden="true"><span lang="hi">बही खाता</span></div>
          <div className="khata__page">
          <div className="head">
            <h2 className="h2" id="ledger-title">The mandi ledger, {int(pairs.length)} quotes</h2>
            <p className="body muted">
              The latest quote for each mandi and crop, set against that crop’s MSP for the season. The matched
              arrivals column is the weight behind every share on this page.
            </p>
          </div>
          <div className="filters">
            <SegmentedControl label="Crop" value={crop} onChange={(v) => { setCrop(v); setShown(PAGE); }}>
              <SegmentedControlItem value="all" label="All crops" />
              {data.live.crops.map((c) => <SegmentedControlItem key={c.crop} value={c.crop} label={cropName(c.crop)} />)}
            </SegmentedControl>
            <Selector label="State" options={stateOptions} value={state} hasClear hasSearch placeholder="All states"
              onChange={(v) => { setState(v); setShown(PAGE); }} width={220} />
            <TextInput label="Mandi or district" type="search" value={query} placeholder="For example Kanpur…"
              onChange={(v) => { setQuery(v); setShown(PAGE); }} width={260} autoComplete="off" htmlName="mandi" />
            <Selector label="Order by" value={sort} onChange={(v) => setSort((v ?? 'gap') as Sort)} width={200}
              options={[{value: 'gap', label: 'Furthest below MSP'}, {value: 'arrivals', label: 'Largest arrivals'},
                {value: 'name', label: 'Mandi name'}]} />
          </div>
          <p className="ledger-count small muted num" aria-live="polite">
            {int(rows.length)} quotes, {int(below)} below MSP{rows.length ? ` (${pct(below / rows.length, 0)} of quotes)` : ''}.
          </p>
          <Table data={visible} columns={columns} idKey={(p) => `${p.id}|${p.crop}`} density="compact" hasHover
            emptyState={<p className="body">No quote matches these filters. Clear the state or the search to see more.</p>} />
          {rows.length > shown && (
            <div className="more">
              <button type="button" className="plainbutton" onClick={() => setShown((n) => n + PAGE * 2)}>
                Show {int(Math.min(PAGE * 2, rows.length - shown))} more of {int(rows.length - shown)}
              </button>
            </div>
          )}
          </div>
          </div>
        </div>
      </section>
    </Theme>
  );
}
