import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";

import { InterviewForm } from "../components/interview-form";
import * as audioDraft from "../lib/audio-draft";
import { PROMPTS, QUESTIONS } from "./handlers";
import { server } from "./server";

function renderInterview() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <InterviewForm />
    </QueryClientProvider>,
  );
}

describe("interview", () => {
  test("shows one question at a time and restores the draft after reload", async () => {
    const user = userEvent.setup();
    localStorage.setItem(
      "hd-interview-draft",
      JSON.stringify({
        roleId: "sales-executive",
        index: 2,
        texts: ["first", "second", "third", "", "", ""],
      }),
    );
    const database = await new Promise<IDBDatabase>((resolve, reject) => {
      const request = indexedDB.open("hd-interview", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("audio");
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
    await new Promise<void>((resolve, reject) => {
      const transaction = database.transaction("audio", "readwrite");
      transaction.objectStore("audio").put(new Blob(["clip"]), "Q3");
      transaction.oncomplete = () => resolve();
      transaction.onerror = () => reject(transaction.error);
    });
    database.close();

    const first = renderInterview();
    expect(await screen.findByRole("heading", { name: PROMPTS[2] })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: PROMPTS[0] })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Role")).toHaveValue("sales-executive");
    expect(screen.getByLabelText("Answer")).toHaveValue("third");
    expect(await screen.findByText("Audio saved for this question")).toBeInTheDocument();
    first.unmount();

    renderInterview();
    expect(await screen.findByRole("heading", { name: PROMPTS[2] })).toBeInTheDocument();
    expect(screen.getByLabelText("Answer")).toHaveValue("third");
    expect(await screen.findByText("Audio saved for this question")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: PROMPTS[1] })).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Role"), "backend-engineer");
    expect(screen.getByLabelText("Answer")).toHaveValue("third");
  });

  test("moves to the next question without showing the previous prompt", async () => {
    const user = userEvent.setup();
    renderInterview();
    expect(await screen.findByRole("heading", { name: PROMPTS[0] })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Answer"), "A specific answer for Q1.");
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("heading", { name: PROMPTS[1] })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: PROMPTS[0] })).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("A specific answer for Q1.")).not.toBeInTheDocument();
    const draft = JSON.parse(localStorage.getItem("hd-interview-draft") ?? "{}");
    expect(draft.index).toBe(1);
    expect(draft.texts[0]).toBe("A specific answer for Q1.");
  });

  test("shows the receipt prompts and resubmits after the interview exists", async () => {
    const user = userEvent.setup();
    const calls: string[] = [];
    server.use(
      http.post("*/api/interviews", async ({ request }) => {
        calls.push(`${request.method} ${new URL(request.url).pathname}`);
        const body = await request.formData();
        expect(body.get("role_id")).toBe("backend-engineer");
        expect(String(body.get("idempotency_key"))).toHaveLength(64);
        return HttpResponse.json({
          receipt: "Your answer arrived.",
          answers: QUESTIONS.map(({ id, prompt }) => ({ question_id: id, prompt })),
        });
      }),
      http.post("*/api/interviews/resubmit", async ({ request }) => {
        calls.push(`${request.method} ${new URL(request.url).pathname}`);
        const body = await request.formData();
        expect(body.get("role_id")).toBe("backend-engineer");
        return HttpResponse.json({
          receipt: "Your answer arrived.",
          answers: QUESTIONS.map(({ id, prompt }) => ({ question_id: id, prompt })),
        });
      }),
    );
    localStorage.setItem(
      "hd-interview-draft",
      JSON.stringify({
        roleId: "backend-engineer",
        index: 5,
        texts: PROMPTS.map((_, index) => `Answer ${index} is specific.`),
      }),
    );

    renderInterview();
    const submit = await screen.findByRole("button", { name: "Submit answers" });
    await waitFor(() => expect(submit).toBeEnabled());
    await user.click(submit);
    expect(await screen.findByRole("heading", { name: "Your answer arrived." })).toBeInTheDocument();
    expect(screen.getByText(PROMPTS[0])).toBeInTheDocument();
    expect(screen.queryByText("Answer 0 is specific.")).not.toBeInTheDocument();
    expect(screen.queryByText("grading guide", { exact: false })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Edit answers" }));
    expect(await screen.findByDisplayValue("Answer 5 is specific.")).toBeInTheDocument();
    const again = screen.getByRole("button", { name: "Submit answers" });
    await waitFor(() => expect(again).toBeEnabled());
    await user.click(again);
    await waitFor(() => {
      expect(calls).toEqual(["POST /api/interviews", "POST /api/interviews/resubmit"]);
    });
  });

  test("keeps a selected audio file when the browser cannot store it", async () => {
    const user = userEvent.setup();
    const save = vi
      .spyOn(audioDraft, "saveAudio")
      .mockRejectedValue(new DOMException("quota", "QuotaExceededError"));
    try {
      renderInterview();
      const input = await screen.findByLabelText("Audio answer");
      await user.upload(input, new File(["clip"], "answer.webm", { type: "audio/webm" }));
      expect(
        await screen.findByText(
          "This browser cannot store the audio. It will stay on this page until you leave.",
        ),
      ).toBeInTheDocument();
      expect(screen.getByText("Audio saved for this question")).toBeInTheDocument();
    } finally {
      save.mockRestore();
    }
  });
});
