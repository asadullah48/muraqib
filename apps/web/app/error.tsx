"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";

export default function ErrorPage() {
  return (
    <Card className="p-6" role="alert">
      <h1 className="text-xl font-bold">The demo server did not answer</h1>
      <p className="mt-2 text-sm text-slate-600">It may be starting again, which can take a minute or two. Nothing was approved or paid.</p>
      <Button className="mt-4" onClick={() => window.location.reload()}>Try again</Button>
    </Card>
  );
}
