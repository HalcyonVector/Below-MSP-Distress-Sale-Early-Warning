const FILTERS = ['crop', 'state', 'q'] as const;

/** A ledger filter held in the page's address. The build has no address, so it draws the ledger with none set. */
export const inAddress = (name: (typeof FILTERS)[number]) =>
  typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get(name);

export const hasFilters = () => FILTERS.some((name) => inAddress(name));
