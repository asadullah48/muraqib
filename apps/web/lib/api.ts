import "server-only";

import { notFound, redirect } from "next/navigation";

import { API_BASE, authHeaders, sessionToken } from "@/lib/session";
import type { CaseDetail, CaseSummary, LedgerEntry } from "@/lib/types";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store", headers: await authHeaders() });
  if (response.status === 401) {
    redirect((await sessionToken()) ? "/login?ended=1" : "/login");
  }
  if (response.status === 404) notFound();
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
