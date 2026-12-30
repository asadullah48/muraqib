const format = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "medium",
  timeZone: "Asia/Dubai"
});

// One fixed time zone, so the hosted server and every browser show the same text.
export function formatTime(value: string): string {
  return `${format.format(new Date(value))} (UAE time)`;
}
