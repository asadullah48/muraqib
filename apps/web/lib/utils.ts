import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function evidenceId(sourceId: string, field: string) {
  return `evidence-${sourceId}-${field}`.replace(/[^a-zA-Z0-9_-]/g, "-");
}
