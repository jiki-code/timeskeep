const VIETNAM_TIME_ZONE = 'Asia/Ho_Chi_Minh';

function vietnamDateParts(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en-GB', {
    timeZone: VIETNAM_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now);
  return Object.fromEntries(parts.map((part) => [part.type, part.value]));
}

export function vietnamDateString(now = new Date()): string {
  const parts = vietnamDateParts(now);
  return `${parts['year']}-${parts['month']}-${parts['day']}`;
}

export function vietnamMonthString(now = new Date()): string {
  return vietnamDateString(now).slice(0, 7);
}

