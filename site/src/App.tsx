import {useEffect, useState} from 'react';
import {loadSite, type SiteData} from './lib/data';
import {Hero} from './sections/Hero';
import {Yard} from './sections/Yard';
import {DistrictMap} from './sections/DistrictMap';
import {StateBoard} from './sections/StateBoard';
import {Ledger} from './sections/Ledger';
import {Warnings} from './sections/Warnings';
import {History} from './sections/History';
import {Model} from './sections/Model';
import {Method} from './sections/Method';
import {Footer} from './sections/Footer';

function Nav() {
  return (
    <nav className="nav" aria-label="Sections">
      <div className="wrap nav__row">
        <a className="wordmark" href="#top" aria-label="Below MSP, back to top">
          Below <span className="wordmark__line">MSP</span>
        </a>
        <ul className="nav__links">
          <li><a href="#floor">Floor</a></li>
          <li><a href="#map">Map</a></li>
          <li><a href="#where">States</a></li>
          <li><a href="#ledger">Ledger</a></li>
          <li><a href="#warnings">Warnings</a></li>
          <li><a href="#history">History</a></li>
          <li><a href="#model">Model</a></li>
          <li><a href="#method">Method</a></li>
        </ul>
      </div>
    </nav>
  );
}

export function App() {
  const [data, setData] = useState<SiteData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    loadSite().then(setData, (e: Error) => setError(e.message));
  }, []);
  useEffect(() => {
    if (data && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView();
  }, [data]);

  if (error) {
    return (
      <main className="wrap status">
        <h1 className="h2">The tracker data did not load</h1>
        <p className="body">{error} Reload the page; if it persists, the daily build may not have published yet.</p>
      </main>
    );
  }
  if (!data) {
    return (
      <main className="wrap status" aria-busy="true">
        <p className="body muted">Weighing the latest mandi quotes…</p>
      </main>
    );
  }
  return (
    <>
      <a className="skip" href="#main">Skip to the data</a>
      <Nav />
      <Hero data={data} />
      <main id="main" tabIndex={-1}>
        <Yard data={data} />
        <DistrictMap data={data} />
        <StateBoard data={data} />
        <Ledger data={data} />
        <Warnings data={data} />
        <History data={data} />
        <Model data={data} />
        <Method data={data} />
      </main>
      <Footer data={data} />
    </>
  );
}
