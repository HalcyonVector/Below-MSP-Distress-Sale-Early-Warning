const INT = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 0});
const ONE = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 1, minimumFractionDigits: 1});
const TWO = new Intl.NumberFormat('en-IN', {maximumFractionDigits: 2, minimumFractionDigits: 2});

export const int = (v: number | null | undefined) => (v == null ? 'n/a' : INT.format(v));
export const one = (v: number | null | undefined) => (v == null ? 'n/a' : ONE.format(v));
export const two = (v: number | null | undefined) => (v == null ? 'n/a' : TWO.format(v));
export const pct = (v: number | null | undefined, digits = 1) =>
  v == null ? 'n/a' : `${(v * 100).toFixed(digits)}%`;
export const rupees = (v: number | null | undefined) => (v == null ? 'n/a' : `₹${INT.format(v)}`);
export const crore = (v: number | null | undefined) => (v == null ? 'n/a' : `₹${TWO.format(v)} crore`);

const TITLE_EXCEPTIONS: Record<string, string> = {
  apmc: 'APMC', and: 'and', of: 'of',
};
export function titleCase(value: string) {
  return value
    .replace(/_/g, ' ')
    .split(' ')
    .map((w, i) => TITLE_EXCEPTIONS[w] && i > 0 ? TITLE_EXCEPTIONS[w] : w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}
export const cropName = (crop: string) => titleCase(crop);
export const stateName = (state: string) => titleCase(state);

const LONG = new Intl.DateTimeFormat('en-IN', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'});
const SHORT = new Intl.DateTimeFormat('en-IN', {day: 'numeric', month: 'short', timeZone: 'UTC'});
const DAY_MONTH = new Intl.DateTimeFormat('en-IN', {day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC'});
const toDate = (iso: string) => new Date(`${iso.slice(0, 10)}T00:00:00Z`);
export const longDate = (iso: string) => LONG.format(toDate(iso));
export const shortDate = (iso: string) => SHORT.format(toDate(iso));
export function dayRange(a: string, b: string) {
  if (a === b) return longDate(a);
  const [ya, ma, da] = a.split('-').map(Number);
  const [yb, mb] = b.split('-').map(Number);
  if (ya === yb && ma === mb) return `${da} to ${DAY_MONTH.format(toDate(b))}`;
  return `${longDate(a)} to ${longDate(b)}`;
}

/* Crop names as they are chalked on a mandi rate board. */
const HINDI: Record<string, string> = {
  paddy: 'धान', wheat: 'गेहूं', maize: 'मक्का', gram: 'चना', mustard: 'सरसों', groundnut: 'मूंगफली',
  bajra: 'बाजरा', jowar: 'ज्वार', ragi: 'रागी', tur: 'अरहर', moong: 'मूंग', urad: 'उड़द', soybean: 'सोयाबीन',
  cotton: 'कपास', barley: 'जौ', masur: 'मसूर', sunflower: 'सूरजमुखी', sesamum: 'तिल', jute: 'जूट', copra: 'खोपरा',
};
export const cropHindi = (crop: string) => HINDI[crop] ?? null;
