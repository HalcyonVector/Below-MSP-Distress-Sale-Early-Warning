import {existsSync, readFileSync} from 'node:fs';
import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import {forPage} from './src/lib/data';

const read = (name: string) => {
  const file = new URL(`./public/data/${name}`, import.meta.url);
  return existsSync(file) ? JSON.parse(readFileSync(file, 'utf8')) : null;
};

/** Puts the tracker data at the end of the page, after its text. Only the map's outlines load later. */
const tracker = {
  name: 'tracker',
  transformIndexHtml() {
    const site = read('site.json');
    if (!site) throw new Error('site/public/data/site.json is missing. Run below-msp site-data first.');
    return [{
      tag: 'script',
      attrs: {type: 'application/json', id: 'tracker'},
      children: JSON.stringify(forPage(site, read('districts.json'))).replaceAll('<', '\\u003c'),
      injectTo: 'body' as const,
    }];
  },
};

export default defineConfig({
  base: './',
  plugins: [react(), tracker],
  server: {port: 5180},
  ssr: {noExternal: [/^@astryxdesign/, /^@stylexjs/]},
});
