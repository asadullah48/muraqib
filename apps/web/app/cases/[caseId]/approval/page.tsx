import { ApprovalPanel } from "@/components/approval-panel";
import { CaseHeader } from "@/components/case-header";
import { CaseNav } from "@/components/case-nav";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function ApprovalPage({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  const detail = await api.case(caseId);
  return (
    <>
      <CaseHeader detail={detail} />
      <CaseNav caseId={caseId} active="approval" />
      <ApprovalPanel detail={detail} />
    </>
  );
}
