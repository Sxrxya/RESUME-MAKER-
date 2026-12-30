/**
 * Anonymous counters shown on /admin/analytics.
 *
 * Only the event name is sent. The browser remembers the date it was last
 * counted, so each browser counts once per day (Indian time) for each event.
 * Counting must never disturb the visitor, so every failure is ignored.
 */
const KEY_PREFIX = 'voltare_counted_';

function todayInIndia() {
  return new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' });
}

/** @param {'entered' | 'generated_pdf'} event */
async function countOncePerDay(event) {
  const key = KEY_PREFIX + event;
  try {
    const today = todayInIndia();
    if (localStorage.getItem(key) === today) return;
    localStorage.setItem(key, today); // set first so repeated calls cannot double count
    const response = await fetch('/api/analytics/event', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ event }),
      keepalive: true,
    });
    if (!response.ok) localStorage.removeItem(key); // try again on the next visit
  } catch {
    try {
      localStorage.removeItem(key);
    } catch { /* storage is blocked: this browser is not counted */ }
  }
}

/** Call when the loader ends. Visits that start on an admin page are not counted. */
export function trackEntered() {
  const { pathname, hash } = window.location;
  if (/\/admin(\/|-|$)/.test(pathname) || /^#\/?admin/.test(hash)) return;
  countOncePerDay('entered');
}

/** Call when a PDF was created. Also counts the visit if the tab was opened yesterday. */
export function trackPdfGenerated() {
  countOncePerDay('entered');
  countOncePerDay('generated_pdf');
}
