import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { EvidenceView } from "@/components/evidence-view";
import { syntheticCase as detail } from "./__fixtures__/synthetic-case";



describe("EvidenceView", () => {
  it("renders untrusted input as visible plain text, never as an executable element", () => {
    const { container } = render(<EvidenceView detail={detail} />);
    expect(screen.getByRole("heading", { name: "Untrusted document content" })).toBeInTheDocument();
    expect(screen.getByText("<script>window.attack = true</script>")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
  });

  it("links the recommendation citation to the exact discrepancy field", () => {
    render(<EvidenceView detail={detail} />);
    const citation = screen.getByRole("link", { name: /match_result:discrepancies.PRICE_OVER_TOLERANCE/ });
    expect(citation).toHaveAttribute(
      "href",
      "#evidence-match_result-discrepancies-PRICE_OVER_TOLERANCE"
    );
  });
});
