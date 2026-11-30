import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AccountRecoveryPage from "@/app/account/recovery/page";
import { sendStaffPasswordResetEmail } from "@/lib/firebase/session";

vi.mock("@/lib/firebase/session", () => ({
  sendStaffPasswordResetEmail: vi.fn(),
}));

describe("account recovery", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("validates the email address before requesting recovery", async () => {
    const user = userEvent.setup();

    render(<AccountRecoveryPage />);
    await user.type(screen.getByLabelText(/email address/i), "not-an-email");
    await user.click(screen.getByRole("button", { name: /send recovery instructions/i }));

    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(sendStaffPasswordResetEmail).not.toHaveBeenCalled();
  });

  it("sends recovery instructions with a normalized email and shows generic success", async () => {
    vi.mocked(sendStaffPasswordResetEmail).mockResolvedValue();
    const user = userEvent.setup();

    render(<AccountRecoveryPage />);
    await user.type(screen.getByLabelText(/email address/i), " Staff@Example.COM ");
    await user.click(screen.getByRole("button", { name: /send recovery instructions/i }));

    await waitFor(() => {
      expect(sendStaffPasswordResetEmail).toHaveBeenCalledWith("staff@example.com");
    });
    expect(await screen.findByRole("status")).toHaveTextContent(
      "If that email has SupportOps access, recovery instructions will arrive shortly.",
    );
    expect(screen.queryByText(/not found/i)).not.toBeInTheDocument();
  });

  it("shows a safe retry message when the provider cannot send recovery mail", async () => {
    vi.mocked(sendStaffPasswordResetEmail).mockRejectedValue(new Error("auth/user-not-found"));
    const user = userEvent.setup();

    render(<AccountRecoveryPage />);
    await user.type(screen.getByLabelText(/email address/i), "staff@example.com");
    await user.click(screen.getByRole("button", { name: /send recovery instructions/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "We could not send recovery instructions. Try again shortly.",
    );
    expect(screen.queryByText(/user-not-found/i)).not.toBeInTheDocument();
  });
});
