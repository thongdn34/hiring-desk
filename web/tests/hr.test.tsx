import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";

import HrPage from "../app/hr/page";
import { PROMPTS } from "./handlers";
import { server } from "./server";

const BOARD = {
  candidates: [
    {
      id: "cand-1",
      created_at: "2026-11-04T08:00:00+00:00",
      answers: [
        {
          id: "ans-audio",
          question_id: "Q1",
          version: 1,
          prompt: PROMPTS[0],
          guide: "1: did the work",
          counts: true,
          kind: "audio",
          body_text: null,
          audio_url: "/hr/answers/ans-audio/audio",
          job: {
            id: "job-audio",
            status: "needs_a_person",
            attempts: 0,
            last_error: null,
            suggestion: null,
          },
          override: null,
        },
        {
          id: "ans-failed",
          question_id: "Q2",
          version: 2,
          prompt: PROMPTS[1],
          guide: "1: met the deadline",
          counts: true,
          kind: "text",
          body_text: "A typed answer.",
          audio_url: null,
          job: {
            id: "job-failed",
            status: "failed",
            attempts: 1,
            last_error: "bad json",
            suggestion: null,
          },
          override: { score: 2, reason: "Earlier note.", created_at: "2026-11-04T09:00:00+00:00" },
        },
        {
          id: "ans-old",
          question_id: "Q2",
          version: 1,
          prompt: PROMPTS[1],
          guide: "1: met the deadline",
          counts: false,
          kind: "text",
          body_text: "An older answer.",
          audio_url: null,
          job: {
            id: "job-old",
            status: "failed",
            attempts: 1,
            last_error: "superseded",
            suggestion: null,
          },
          override: null,
        },
      ],
    },
  ],
};

function useHrApi() {
  const boardCalls = { count: 0 };
  server.use(
    http.post("*/api/hr/session", () => HttpResponse.json({ mock: true, label: "Mock sign-in" })),
    http.get("*/api/hr/roles", () =>
      HttpResponse.json([{ id: "backend-engineer", name: "Backend Engineer" }]),
    ),
    http.get("*/api/hr/roles/:roleId/board", () => {
      boardCalls.count += 1;
      return HttpResponse.json(BOARD);
    }),
  );
  return boardCalls;
}

function renderDesk() {
  return render(<HrPage />);
}

async function signIn() {
  const user = userEvent.setup();
  renderDesk();
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByText("cand-1")).toBeInTheDocument();
  return user;
}

describe("HR desk", () => {
  test("keeps the mock sign-in label before and after the session response", async () => {
    const user = userEvent.setup();
    useHrApi();
    renderDesk();

    expect(screen.getByText("Mock sign-in")).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Backend Engineer" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(screen.getByText("Mock sign-in")).toBeInTheDocument();
    expect(await screen.findByRole("option", { name: "Backend Engineer" })).toBeInTheDocument();
    expect(await screen.findByText("cand-1")).toBeInTheDocument();
  });

  test("refetch loads the board again", async () => {
    const boardCalls = useHrApi();
    const user = await signIn();
    const first = boardCalls.count;

    await user.click(screen.getByRole("button", { name: "Refetch" }));

    await waitFor(() => expect(boardCalls.count).toBe(first + 1));
  });

  test("plays an audio answer and retries only a current failed job", async () => {
    const calls: string[] = [];
    useHrApi();
    server.use(
      http.post("*/api/hr/jobs/:jobId/retry", ({ params }) => {
        calls.push(String(params.jobId));
        return HttpResponse.json({ status: "queued" });
      }),
    );
    const user = await signIn();

    const audio = document.querySelector("audio");
    expect(audio).toHaveAttribute("src", "/api/hr/answers/ans-audio/audio");
    expect(audio).toHaveAttribute("controls");

    const current = screen.getByText("A typed answer.").closest("tr");
    const older = screen.getByText("An older answer.").closest("tr");
    expect(current).not.toBeNull();
    expect(older).not.toBeNull();
    await user.click(within(current as HTMLElement).getByRole("button", { name: "Retry" }));
    expect(within(older as HTMLElement).queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
    await waitFor(() => expect(calls).toEqual(["job-failed"]));
  });

  test("keeps override disabled until a score and a reason are present", async () => {
    const saved: unknown[] = [];
    useHrApi();
    server.use(
      http.post("*/api/hr/answers/:answerId/override", async ({ request, params }) => {
        saved.push({ answerId: String(params.answerId), body: await request.json() });
        return HttpResponse.json({ score: 3, reason: "HR checked the answer." });
      }),
    );
    const user = await signIn();
    const row = screen.getByText("A typed answer.").closest("tr") as HTMLElement;
    const save = within(row).getByRole("button", { name: "Save override" });

    expect(save).toBeDisabled();
    await user.selectOptions(within(row).getByRole("combobox", { name: "Score" }), "3");
    expect(save).toBeDisabled();
    await user.type(within(row).getByRole("textbox", { name: "Reason" }), "   ");
    expect(save).toBeDisabled();
    await user.clear(within(row).getByRole("textbox", { name: "Reason" }));
    await user.type(within(row).getByRole("textbox", { name: "Reason" }), "HR checked the answer.");
    expect(save).toBeEnabled();
    await user.click(save);
    await waitFor(() =>
      expect(saved).toEqual([
        { answerId: "ans-failed", body: { score: 3, reason: "HR checked the answer." } },
      ]),
    );
    expect(within(row).getByText("Earlier note.")).toBeInTheDocument();
    expect(screen.getAllByText("1: met the deadline").length).toBeGreaterThan(0);
  });

  test("shows the pack id and hides actions when an answer has no job", async () => {
    server.use(
      http.post("*/api/hr/session", () => HttpResponse.json({ mock: true, label: "Mock sign-in" })),
      http.get("*/api/hr/roles", () =>
        HttpResponse.json([{ id: "sales-executive", name: "Sales Executive" }]),
      ),
      http.get("*/api/hr/roles/:roleId/board", () =>
        HttpResponse.json({
          candidates: [
            {
              id: "9b0b6b2e-3c1a-4f0e-9d2a-6e1c0b7a4d11",
              pack_id: "C2052",
              created_at: "2026-09-18T17:55:00+00:00",
              answers: [
                {
                  id: "ans-early",
                  question_id: "Q3",
                  version: 1,
                  prompt: PROMPTS[2],
                  guide: "1: both views",
                  counts: false,
                  kind: "text",
                  body_text: "The first recording.",
                  audio_url: null,
                  job: null,
                  override: null,
                },
              ],
            },
          ],
        }),
      ),
    );
    const user = userEvent.setup();
    renderDesk();
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "C2052" })).toBeInTheDocument();
    expect(screen.queryByText("9b0b6b2e-3c1a-4f0e-9d2a-6e1c0b7a4d11")).not.toBeInTheDocument();
    const row = screen.getByText("The first recording.").closest("tr") as HTMLElement;
    expect(within(row).queryByRole("button", { name: "Retry" })).not.toBeInTheDocument();
    expect(within(row).queryByRole("button", { name: "Save override" })).not.toBeInTheDocument();
    expect(within(row).queryByText("Queued")).not.toBeInTheDocument();
  });
});
