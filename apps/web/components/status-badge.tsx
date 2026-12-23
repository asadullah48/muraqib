import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Clock3,
  ShieldX
} from "lucide-react";

import type { CaseStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const config = {
  OPEN: { label: "Open", icon: CircleDashed, style: "border-slate-300 bg-slate-50 text-slate-700" },
  PENDING_APPROVAL: { label: "Pending approval", icon: Clock3, style: "border-amber-300 bg-amber-50 text-amber-900" },
  EXECUTED: { label: "Executed", icon: CheckCircle2, style: "border-emerald-300 bg-emerald-50 text-emerald-900" },
  DENIED: { label: "Denied", icon: ShieldX, style: "border-rose-300 bg-rose-50 text-rose-900" },
  UNRESOLVED: { label: "Unresolved", icon: AlertTriangle, style: "border-orange-300 bg-orange-50 text-orange-900" }
} satisfies Record<CaseStatus, { label: string; icon: typeof CircleDashed; style: string }>;

export function StatusBadge({ status }: { status: CaseStatus }) {
  const item = config[status];
  const Icon = item.icon;
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold", item.style)}>
      <Icon aria-hidden="true" className="h-3.5 w-3.5" />
      {item.label}
    </span>
  );
}
