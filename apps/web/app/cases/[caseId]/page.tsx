import { CaseHeader } from "@/components/case-header";
import { CaseNav } from "@/components/case-nav";
import { EvidenceView } from "@/components/evidence-view";
import { api } from "@/lib/api";

export const dynamic = "force-dynamic";

export default async function CaseDetailPage({ params }: { params: Promise<{ caseId: string }> }) {
  const { caseId } = await params;
  const detail = await api.case(caseId);
  return (
    <>
      <CaseHeader detail={detail} />
      <CaseNav caseId={caseId} active="evidence" />
      <EvidenceView detail={detail} />
    </>
  );
}
