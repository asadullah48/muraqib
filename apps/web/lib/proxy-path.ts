// The browser may reach only the case and ledger routes through the web server.
// Login routes are not here: they would hand the login token to the page's JavaScript.
export function proxyPath(segments: string[]): string | null {
  if (segments.some((segment) => segment === "" || segment === "." || segment === "..")) return null;
  if (segments[0] !== "v1" || !["cases", "ledger"].includes(segments[1])) return null;
  return `/${segments.map(encodeURIComponent).join("/")}`;
}
