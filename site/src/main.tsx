import {StrictMode} from 'react';
import {createRoot} from 'react-dom/client';
import '@astryxdesign/core/reset.css';
import '@astryxdesign/core/astryx.css';
import '@astryxdesign/theme-neutral/theme.css';
import './site.css';
import {Theme} from '@astryxdesign/core/theme';
import {mandiTheme} from './theme';
import {App} from './App';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Theme theme={mandiTheme} mode="dark">
      <App />
    </Theme>
  </StrictMode>,
);
