import "server-only";

import type { CaseDetail, CaseSummary, LedgerEntry } from "@/lib/types";

const API_BASE = process.env.MURAQIB_API_BASE_URL ?? "http://127.0.0.1:8000";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Muraqib API ${response.status}: ${await response.text()}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  cases: () => getJson<CaseSummary[]>("/v1/cases"),
  case: (caseId: string) => getJson<CaseDetail>(`/v1/cases/${encodeURIComponent(caseId)}`),
  ledger: (caseId: string) =>
    getJson<LedgerEntry[]>(`/v1/cases/${encodeURIComponent(caseId)}/ledger`),
  verify: () =>
    getJson<{ intact: boolean; first_broken_seq: number | null }>("/v1/ledger/verify")
};
