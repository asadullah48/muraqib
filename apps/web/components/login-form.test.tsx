import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LoginForm } from "@/components/login-form";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

function stubServer(ready: boolean) {
  const request = vi.fn(async (url: string) => url === "/api/wake"
    ? { ok: true, status: 200, json: async () => ({ ready }) }
    : { ok: false, status: 401, json: async () => ({ detail: "Wrong username or password." }) });
  vi.stubGlobal("fetch", request);
  return request;
}

describe("LoginForm", () => {
  it("keeps the button off while the demo server is starting", async () => {
    const request = stubServer(false);
    render(<LoginForm ended={false} />);
    await waitFor(() => expect(request).toHaveBeenCalled());
    expect(screen.getByRole("button", { name: "Log in" })).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("Starting the demo server");
  });

  it("shows a refused login and says when the last session ended", async () => {
    stubServer(true);
    render(<LoginForm ended />);
    expect(screen.getByText(/Your last session ended/)).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Log in" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "judge" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong" } });
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password.");
  });
});
