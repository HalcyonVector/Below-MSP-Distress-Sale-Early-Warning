import type {SiteData} from './lib/data';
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

export function App({data}: {data: SiteData}) {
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
