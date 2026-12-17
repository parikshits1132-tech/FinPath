import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "../api";
import { useAuth } from "../auth";
import CreateAccountPage from "../pages/auth/CreateAccountPage";
import LoginPage from "../pages/auth/LoginPage";

vi.mock("../auth", () => ({ useAuth: vi.fn() }));
vi.mock("../lib/theme", () => ({
  useTheme: () => ({ theme: "light", setTheme: vi.fn() }),
}));

const login = vi.fn();
const register = vi.fn();

function renderAuthPage(page: React.ReactNode) {
  vi.mocked(useAuth).mockReturnValue({
    user: null,
    loading: false,
    login,
    register,
    logout: vi.fn(),
  });

  return render(
    <MemoryRouter initialEntries={["/auth"]}>
      <Routes>
        <Route path="/auth" element={page} />
        <Route path="/dashboard" element={<p>Dashboard destination</p>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  localStorage.clear();
});

describe("authentication pages", () => {
  it("starts sign-in empty and validates an empty email on blur", () => {
    renderAuthPage(<LoginPage />);

    const email = screen.getByRole("textbox", { name: "Work email" });
    expect(email).toHaveValue("");
    expect(screen.getByRole("checkbox", { name: "Remember me" })).not.toBeChecked();

    fireEvent.blur(email);
    expect(screen.getByRole("alert")).toHaveTextContent("Enter a valid email address.");
    expect(email).toHaveAttribute("aria-invalid", "true");
  });

  it("maps a rejected login to the accessible credential error", async () => {
    login.mockRejectedValueOnce(new ApiError(401, "Invalid email or password"));
    renderAuthPage(<LoginPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "incorrect" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByText("Email or password is incorrect."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
  });

  it("shows a locked state only when the server returns HTTP 423", async () => {
    login.mockRejectedValueOnce(new ApiError(423, "Account locked"));
    renderAuthPage(<LoginPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("temporarily locked");
  });

  it("shows the offline state for a network request failure", async () => {
    login.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    renderAuthPage(<LoginPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByText("You're offline. Check your connection and try again."),
    ).toBeInTheDocument();
  });

  it("shows loading and prevents another submit while login is pending", async () => {
    let finishLogin: (() => void) | undefined;
    login.mockReturnValueOnce(
      new Promise<void>((resolve) => {
        finishLogin = resolve;
      }),
    );
    renderAuthPage(<LoginPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "correct-password" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const loadingButton = await screen.findByRole("button", { name: "Please wait..." });
    expect(loadingButton).toBeDisabled();
    expect(login).toHaveBeenCalledTimes(1);
    finishLogin?.();
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Signed in successfully"));
  });

  it("keeps sign-up fields empty and leaves terms unchecked by default", () => {
    renderAuthPage(<CreateAccountPage />);

    expect(screen.getByRole("textbox", { name: "Full name" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "Work email" })).toHaveValue("");
    expect(screen.getByLabelText("Password")).toHaveValue("");
    expect(screen.getByRole("checkbox", { name: /I agree to Finpath/i })).not.toBeChecked();
    expect(screen.queryByText("Preview:")).not.toBeInTheDocument();
    expect(screen.queryByText("Check your inbox")).not.toBeInTheDocument();
  });

  it("shows the real duplicate-email response and a sign-in link", async () => {
    register.mockRejectedValueOnce(new ApiError(409, "An account with this email already exists"));
    renderAuthPage(<CreateAccountPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Full name" }), {
      target: { value: "Test User" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password1!" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: /I agree to Finpath/i }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("already exists");
    expect(screen.getByRole("link", { name: "Sign in instead" })).toHaveAttribute("href", "/login");
  });

  it("shows completion only after registration succeeds and routes from its button", async () => {
    register.mockResolvedValueOnce(undefined);
    renderAuthPage(<CreateAccountPage />);

    fireEvent.change(screen.getByRole("textbox", { name: "Full name" }), {
      target: { value: "Test User" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Work email" }), {
      target: { value: "user@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password1!" },
    });
    fireEvent.click(screen.getByRole("checkbox", { name: /I agree to Finpath/i }));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "You're all set" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Go to dashboard" }));
    expect(await screen.findByText("Dashboard destination")).toBeInTheDocument();
  });
});
