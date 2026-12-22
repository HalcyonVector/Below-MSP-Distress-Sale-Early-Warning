import type {SiteData} from '../lib/data';
import {longDate} from '../lib/format';

export const REPO = 'https://github.com/HalcyonVector/Below-MSP-Distress-Sale-Early-Warning';

function Out({href, children}: {href: string; children: React.ReactNode}) {
  return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
}

export function Footer({data}: {data: SiteData}) {
  return (
    <footer className="footer" aria-labelledby="footer-title">
      <div className="wrap">
        <h2 className="sr-only" id="footer-title">About this tracker</h2>
        <div className="footer__cols">
          <section aria-labelledby="f-about">
            <h2 id="f-about">About</h2>
            <p>
              Measures how much mandi produce sells below the Minimum Support Price and warns 7 and 14 days ahead
              which mandis may follow. Estimates from reported quotes, not a count of every sale, and not advice.
            </p>
            <p>Snapshot {data.live.snapshot}, built {longDate(data.generated_at)}.</p>
            <Out href={REPO}>Source code and method</Out>
            <p><Out href="https://huggingface.co/datasets/Sagnik606/below-msp-distress-sale">Public dataset and warning receipts</Out></p>
          </section>
          <section aria-labelledby="f-data">
            <h2 id="f-data">Data</h2>
            <ul>
              <li><Out href="https://agmarknet.gov.in/">Agmarknet</Out>, daily mandi prices and arrivals</li>
              <li><Out href="https://www.data.gov.in/resource/current-daily-price-various-commodities-various-markets-mandi">data.gov.in</Out>, the daily price feed</li>
              <li><Out href="https://agmarknet.ceda.ashoka.edu.in/">CEDA Agri Market Data, Ashoka University</Out>, the 2022 to 2025 history</li>
              <li><Out href="https://www.pib.gov.in/PressReleasePage.aspx?PRID=2148518">PIB and CACP releases</Out>, MSP by crop and season</li>
              <li><Out href="https://www.geoboundaries.org/">geoBoundaries</Out>, India district outlines (2021, ODbL 1.0)</li>
            </ul>
          </section>
          <section aria-labelledby="f-refs">
            <h2 id="f-refs">References</h2>
            <ul>
              <li><Out href="https://cacp.da.gov.in/">Commission for Agricultural Costs and Prices</Out>, how MSP is set</li>
              <li><Out href="https://papers.nips.cc/paper_files/paper/2017/hash/6449f44a102fde848669bdd9eb6b76fa-Abstract.html">Ke et al. 2017, LightGBM</Out></li>
              <li><Out href="https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0118432">Saito and Rehmsmeier 2015</Out>, precision-recall for rare outcomes</li>
              <li><Out href="https://doi.org/10.1016/S0169-2070(00)00065-0">Tashman 2000</Out>, rolling-origin evaluation</li>
              <li><Out href="https://scikit-learn.org/stable/modules/calibration.html">Probability calibration</Out>, reliability and Brier score</li>
            </ul>
          </section>
        </div>
        <p className="footer__bar small">
          <span>Built by <strong>Sagnik</strong></span>
          <Out href="https://github.com/HalcyonVector">GitHub @HalcyonVector</Out>
          <Out href={REPO}>Repository</Out>
          <Out href={`${REPO}/blob/main/LICENSE`}>MIT License</Out>
        </p>
      </div>
    </footer>
  );
}
