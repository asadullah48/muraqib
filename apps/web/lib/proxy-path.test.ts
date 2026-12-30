import { describe, expect, it } from "vitest";

import { proxyPath } from "@/lib/proxy-path";

describe("proxyPath", () => {
  it("forwards case and ledger routes", () => {
    expect(proxyPath(["v1", "cases", "CASE-CLEAN", "commit"])).toBe("/v1/cases/CASE-CLEAN/commit");
    expect(proxyPath(["v1", "ledger", "verify"])).toBe("/v1/ledger/verify");
  });

  it.each([
    [["v1", "session"]],
    [["v1", "session", "reset"]],
    [["v1", "cases", "..", "session"]],
    [["health"]],
    [["v1"]],
    [["", "v1", "cases"]]
  ])("refuses %j", (segments) => {
    expect(proxyPath(segments)).toBeNull();
  });

  it("keeps an encoded slash inside one segment", () => {
    expect(proxyPath(["v1", "cases", "../session"])).toBe("/v1/cases/..%2Fsession");
  });
});
