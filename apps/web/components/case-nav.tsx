import { ClipboardCheck, FileSearch, ScrollText } from "lucide-react";
import Link from "next/link";

import { cn } from "@/lib/utils";

const items = [
  { key: "evidence", label: "Evidence", icon: FileSearch, suffix: "" },
  { key: "approval", label: "Approval", icon: ClipboardCheck, suffix: "/approval" },
  { key: "audit", label: "Audit trail", icon: ScrollText, suffix: "/audit" }
] as const;

export function CaseNav({ caseId, active }: { caseId: string; active: (typeof items)[number]["key"] }) {
  return (
    <nav aria-label="Case sections" className="mt-6 border-b border-line">
      <ul className="flex gap-6 overflow-x-auto">
        {items.map((item) => {
          const Icon = item.icon;
          const selected = active === item.key;
          return (
            <li key={item.key}>
              <Link
                aria-current={selected ? "page" : undefined}
                className={cn(
                  "flex items-center gap-2 whitespace-nowrap border-b-2 px-1 py-3 text-sm font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal",
                  selected ? "border-signal text-ink" : "border-transparent text-slate-500 hover:text-ink"
                )}
                href={`/cases/${caseId}${item.suffix}`}
              >
                <Icon aria-hidden="true" className="h-4 w-4" />
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
