import {createRoot, hydrateRoot} from 'react-dom/client';
import {flushSync} from 'react-dom';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import '@astryxdesign/theme-neutral/theme.css';
import './themes/mandi/mandi-board.css';
import './site.css';
import {Page} from './Page';
import {hasFilters} from './lib/address';

const root = document.getElementById('root')!;
const page = <Page data={JSON.parse(document.getElementById('tracker')!.textContent!)} />;
// The published page holds the ledger unfiltered, so a link with filters is drawn afresh over it.
if (root.hasChildNodes() && !hasFilters()) hydrateRoot(root, page);
else flushSync(() => createRoot(root).render(page));
