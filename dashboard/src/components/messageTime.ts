/** When a message was said: relative on the bubble ("5 min ago"), the full
 * date and time in its tooltip. Epoch seconds in, the viewer's time zone. */
const MINUTE_S = 60;
const HOUR_S = 60 * MINUTE_S;
const DAY_S = 24 * HOUR_S;
const RELATIVE_DAYS = 7; // older than a week: the date itself

const fullFormat = new Intl.DateTimeFormat("en-GB", {
  weekday: "short", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit",
});

export function relativeTime(epochSeconds: number, now: number): string {
  if (!epochSeconds) return "";
  const ago = Math.max(0, now - epochSeconds);
  if (ago < MINUTE_S) return "just now";
  if (ago < HOUR_S) return `${Math.floor(ago / MINUTE_S)} min ago`;
  if (ago < DAY_S) return `${Math.floor(ago / HOUR_S)} h ago`;
  if (ago < RELATIVE_DAYS * DAY_S) return `${Math.floor(ago / DAY_S)} d ago`;
  const date = new Date(epochSeconds * 1000);
  const sameYear = date.getFullYear() === new Date(now * 1000).getFullYear();
  return date.toLocaleDateString("en-GB", sameYear ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" });
}

export function fullDateTime(epochSeconds: number): string {
  return epochSeconds ? fullFormat.format(new Date(epochSeconds * 1000)) : "";
}
