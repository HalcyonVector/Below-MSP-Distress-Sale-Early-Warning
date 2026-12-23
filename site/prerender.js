// Writes the page's text and charts into dist/index.html, so they show before any script has loaded.
import {readFileSync, writeFileSync} from 'node:fs';
import {render} from './node_modules/.prerender/prerender.js';

const file = new URL('./dist/index.html', import.meta.url);
const html = readFileSync(file, 'utf8');
const tracker = html.match(/<script type="application\/json" id="tracker">(.*?)<\/script>/s);
const empty = '<div id="root"></div>';
if (!tracker || !html.includes(empty)) throw new Error('dist/index.html has no tracker data or no empty root to fill');
const page = render(JSON.parse(tracker[1]));
if (!page.includes('<h1')) throw new Error('The rendered page has no headline');
writeFileSync(file, html.replace(empty, () => `<div id="root">${page}</div>`));
console.log(`Wrote ${page.length} characters of page into dist/index.html`);
