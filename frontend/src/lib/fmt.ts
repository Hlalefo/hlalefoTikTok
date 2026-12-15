export const k = (n: number | null | undefined): string => {
  if (n == null || Number.isNaN(n)) return "–";
  const a = Math.abs(n);
  if (a >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (a >= 1e4) return `${Math.round(n / 1e3)}K`;
  if (a >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return `${Math.round(n)}`;
};
export const pct = (n: number | null | undefined, d = 1) => (n == null ? "–" : `${n.toFixed(d)}%`);
export const x = (n: number | null | undefined) => (n == null ? "–" : `${n.toFixed(1)}×`);
export const signed = (n: number | null | undefined) => (n == null ? "–" : `${n >= 0 ? "+" : ""}${n}`);
export const dshort = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-ZA", { day: "numeric", month: "short" }) : "–");
export const dlong = (iso: string) => new Date(iso + "T12:00:00").toLocaleDateString("en-ZA", { weekday: "long", day: "numeric", month: "short" });
export const ago = (hours: number | null) => {
  if (hours == null) return "never";
  if (hours < 1) return "just now";
  if (hours < 48) return `${Math.round(hours)}h ago`;
  return `${Math.round(hours / 24)}d ago`;
};
export const delta = (cur: number | null, prev: number | null) => (cur != null && prev ? ((cur / prev - 1) * 100) : null);
