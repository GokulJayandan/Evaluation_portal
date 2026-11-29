import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EvaluationForm, Login } from "./page";

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("administrator and evaluator portal controls", () => {
  it("submits the sign-in form and returns the server session details", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true, status: 200,
      json: async () => ({ user: { id: "u-1", role: "EVALUATOR", display_name: "Judge", must_change_password: false }, csrf_token: "csrf" }),
    });
    vi.stubGlobal("fetch", fetchMock);
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin}/>);
    fireEvent.click(screen.getByRole("button", { name: /evaluator/i }));
    fireEvent.change(screen.getByLabelText("Name or evaluator ID"), { target: { value: "Judge" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "temporary" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(expect.objectContaining({ role: "EVALUATOR" }), "csrf"));
    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/api/v1/auth/login"), expect.objectContaining({ credentials: "include" }));
  });

  it("starts admin sign-in without an authenticator field", () => {
    render(<Login onLogin={vi.fn()}/>);
    fireEvent.click(screen.getByRole("button", { name: /administrator/i }));
    expect(screen.getByLabelText("Administrator name")).toBeInTheDocument();
    expect(screen.queryByLabelText("Authenticator code")).not.toBeInTheDocument();
  });

  it("enrolls an initial admin in MFA before completing sign-in", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ mfa_setup_required: true, mfa_secret: "JBSWY3DPEHPK3PXP" }) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ user: { id: "admin-1", role: "ADMIN", display_name: "Gokul", must_change_password: false }, csrf_token: "csrf-admin" }) });
    vi.stubGlobal("fetch", fetchMock);
    const onLogin = vi.fn();
    render(<Login onLogin={onLogin}/>);
    fireEvent.click(screen.getByRole("button", { name: /administrator/i }));
    fireEvent.change(screen.getByLabelText("Administrator name"), { target: { value: "Gokul" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Strong-Admin-Password-2026!" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(await screen.findByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    expect(onLogin).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Authenticator code"), { target: { value: "123456" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    await waitFor(() => expect(onLogin).toHaveBeenCalledWith(expect.objectContaining({ role: "ADMIN" }), "csrf-admin"));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("renders criterion bounds and disables marks when the event is locked", () => {
    render(<EvaluationForm eventId="event-1" team={{ id: "team-1", team_code: "T1", name: "North Star", project_title: "Transit", project_description: "" }} criteria={[
      { id: "criterion-1", key: "impact", name: "Impact", description: "Usefulness", max_score: "10", decimal_places: 1, required: true },
    ]} evaluation={undefined} scores={{ "criterion-1": { score: "", comment: "" } }} setScores={vi.fn()} locked onSaved={vi.fn()}/>);
    expect(screen.getByRole("spinbutton", { name: "Impact score out of 10" })).toBeDisabled();
    expect(screen.getByText(/max 10/)).toBeInTheDocument();
    expect(screen.getByText(/closed or locked/i)).toBeInTheDocument();
  });
});
