import {StrictMode} from 'react';
import {Theme} from '@astryxdesign/core/theme';
import {App} from './App';
import type {SiteData} from './lib/data';
import {mandiBoardTheme} from './themes/mandi/mandi-board.js';

/** The whole page. The build renders it to HTML and the browser takes over from there, so both must use this. */
export const Page = ({data}: {data: SiteData}) => (
  <StrictMode>
    <Theme theme={mandiBoardTheme} mode="light">
      <App data={data} />
    </Theme>
  </StrictMode>
);
