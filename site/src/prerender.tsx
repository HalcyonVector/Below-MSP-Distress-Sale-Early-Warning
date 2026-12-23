import {renderToString} from 'react-dom/server';
import {Page} from './Page';
import type {SiteData} from './lib/data';

export const render = (data: SiteData) => renderToString(<Page data={data} />);
