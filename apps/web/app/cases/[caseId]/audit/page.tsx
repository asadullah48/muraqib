import { AuditView } from "@/components/audit-view";
import { CaseHeader } from "@/components/case-header";
import { CaseNav } from "@/components/case-nav";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function AuditPage({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  const [detail, entries, verification] = await Promise.all([
    api.case(caseId),
    api.ledger(caseId),
    api.verify()
  ]);
  return (
    <>
      <CaseHeader detail={detail} />
      <CaseNav caseId={caseId} active="audit" />
      <AuditView caseId={caseId} entries={entries} initialVerification={verification} />
    </>
  );
}
