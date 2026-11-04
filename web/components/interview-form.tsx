"use client";

import { useForm } from "@tanstack/react-form";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeftIcon, ArrowRightIcon, CheckIcon } from "@phosphor-icons/react/ssr";
import { useEffect, useRef, useState } from "react";

import { loadAudio, saveAudio } from "../lib/audio-draft";
import { loadDraft, saveDraft, type InterviewDraft } from "../lib/draft";

type Role = { id: string; name: string };
type Question = { id: string; position: number; prompt: string };
type Receipt = { receipt: string; answers: { question_id: string; prompt: string }[] };
type Values = { roleId: string; index: number; texts: string[] };

const EMPTY_TEXTS = ["", "", "", "", "", ""];
const AUDIO_QUOTA = "This browser cannot store the audio. It will stay on this page until you leave.";

function newKey(): string {
  const bytes = new Uint8Array(32);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function InterviewForm() {
  const initial = loadDraft();
  const [roleId, setRoleId] = useState(initial?.roleId ?? "");
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [audio, setAudio] = useState<Record<string, Blob>>({});
  const [audioError, setAudioError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const runtime = useRef({
    audio: {} as Record<string, Blob>,
    questions: [] as Question[],
    resubmit: false,
  });

  const current = useQuery({
    queryKey: ["current-interview"],
    retry: false,
    queryFn: async () => {
      const response = await fetch("/api/interviews/current", { credentials: "include" });
      if (response.status === 401) return null;
      if (!response.ok) throw new Error("current interview");
      return (await response.json()) as Receipt;
    },
  });
  const roles = useQuery({
    queryKey: ["roles"],
    queryFn: async () => {
      const response = await fetch("/api/roles");
      if (!response.ok) throw new Error("roles");
      return (await response.json()) as Role[];
    },
  });

  const form = useForm({
    defaultValues: {
      roleId: initial?.roleId ?? "",
      index: initial?.index ?? 0,
      texts: initial?.texts ?? [...EMPTY_TEXTS],
    } satisfies Values,
    onSubmit: async ({ value }) => {
      const questions = runtime.current.questions;
      if (questions.length !== 6) return;
      const body = new FormData();
      body.set("role_id", value.roleId);
      body.set("idempotency_key", newKey());
      questions.forEach((question, itemIndex) => {
        const file = runtime.current.audio[question.id];
        if (file) {
          body.set(question.id, file, file instanceof File ? file.name : "answer.webm");
        } else {
          body.set(question.id, value.texts[itemIndex] ?? "");
        }
      });
      const path = runtime.current.resubmit ? "/api/interviews/resubmit" : "/api/interviews";
      const response = await fetch(path, { method: "POST", body, credentials: "include" });
      const payload = (await response.json().catch(() => null)) as { detail?: string } & Receipt;
      if (!response.ok) {
        setSaveError(payload?.detail ?? "The interview could not be saved.");
        return;
      }
      setSubmitted(true);
      setSaveError(null);
      setReceipt(payload);
    },
  });

  runtime.current.audio = audio;
  runtime.current.resubmit = submitted || current.data != null;

  useEffect(() => {
    let cancelled = false;
    loadAudio()
      .then((stored) => {
        if (!cancelled) setAudio((currentAudio) => ({ ...stored, ...currentAudio }));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!roleId && roles.data?.[0]) {
      setRoleId(roles.data[0].id);
      form.setFieldValue("roleId", roles.data[0].id);
    }
  }, [form, roleId, roles.data]);

  const questions = useQuery({
    queryKey: ["questions", roleId],
    enabled: Boolean(roleId),
    queryFn: async () => {
      const response = await fetch(`/api/roles/${roleId}/questions`);
      if (!response.ok) throw new Error("questions");
      return (await response.json()) as Question[];
    },
  });
  runtime.current.questions = questions.data ?? [];

  function persist(next: InterviewDraft) {
    saveDraft(next);
  }

  if (receipt) {
    return (
      <main id="content" className="page page-interview">
        <div className="panel">
          <p className="eyebrow">Receipt</p>
          <h1>{receipt.receipt}</h1>
          <ol className="receipt-list">
            {receipt.answers.map((answer) => (
              <li key={answer.question_id}>{answer.prompt}</li>
            ))}
          </ol>
          <button className="button button-quiet" type="button" onClick={() => setReceipt(null)}>
            Edit answers
          </button>
        </div>
      </main>
    );
  }

  return (
    <main id="content" className="page page-interview">
      <form
        className="panel"
        onSubmit={(event) => {
          event.preventDefault();
          void form.handleSubmit();
        }}
      >
        <form.Subscribe selector={(state) => ({ values: state.values, isSubmitting: state.isSubmitting })}>
          {({ values, isSubmitting }) => {
            const list = questions.data ?? [];
            const index = Math.min(Math.max(values.index, 0), 5);
            const question = list[index];
            const complete =
              list.length === 6 &&
              list.every((item, itemIndex) => {
                const text = values.texts[itemIndex]?.trim() ?? "";
                return Boolean(audio[item.id]) || text.length > 0;
              });
            const locked = submitted || current.data != null;
            return (
              <>
                <div className="page-intro">
                  <p className="eyebrow">Interview</p>
                  <h1>Answer one question at a time</h1>
                </div>
                <form.Field name="roleId">
                  {(field) => (
                    <div className="field">
                      <label htmlFor="role">Role</label>
                      <select
                        className="control"
                        id="role"
                        value={field.state.value}
                        disabled={locked}
                        aria-describedby={locked ? "role-lock" : undefined}
                        onChange={(event) => {
                          if (locked) return;
                          field.handleChange(event.target.value);
                          setRoleId(event.target.value);
                          persist({ roleId: event.target.value, index: values.index, texts: values.texts });
                        }}
                      >
                        {(roles.data ?? []).map((role) => (
                          <option key={role.id} value={role.id}>
                            {role.name}
                          </option>
                        ))}
                      </select>
                      {locked ? (
                        <p className="hint" id="role-lock">
                          The role stays fixed once an interview exists in this browser.
                        </p>
                      ) : null}
                    </div>
                  )}
                </form.Field>
                {question ? (
                  <>
                    <div>
                      <p id="question-progress">{`Question ${index + 1} of 6`}</p>
                      <ol className="progress" aria-hidden="true">
                        {Array.from({ length: 6 }, (_, step) => (
                          <li
                            key={step}
                            className={step < index ? "is-done" : step === index ? "is-current" : undefined}
                          />
                        ))}
                      </ol>
                    </div>
                    <h2 className="prompt">{question.prompt}</h2>
                    <form.Field name="texts">
                      {(field) => (
                        <div className="field">
                          <label htmlFor="answer">Answer</label>
                          <textarea
                            className="control"
                            id="answer"
                            value={field.state.value[index] ?? ""}
                            aria-describedby="answer-hint"
                            onChange={(event) => {
                              const next = [...field.state.value];
                              next[index] = event.target.value;
                              field.handleChange(next);
                              persist({ roleId: values.roleId, index: values.index, texts: next });
                            }}
                          />
                          <p className="hint" id="answer-hint">
                            Type an answer, or attach audio for this question.
                          </p>
                        </div>
                      )}
                    </form.Field>
                    <div className="field">
                      <label htmlFor="audio">Audio answer</label>
                      <input
                        className="control"
                        id="audio"
                        type="file"
                        accept="audio/mpeg,audio/mp4,audio/wav,audio/webm,audio/ogg"
                        onChange={(event) => {
                          const file = event.target.files?.[0];
                          if (!file) return;
                          setAudio((currentAudio) => ({ ...currentAudio, [question.id]: file }));
                          void saveAudio(question.id, file).catch(() => setAudioError(AUDIO_QUOTA));
                        }}
                      />
                      {audio[question.id] ? (
                        <p className="save-note" role="status">
                          <CheckIcon size={20} weight="regular" aria-hidden="true" />
                          Audio saved for this question
                        </p>
                      ) : null}
                    </div>
                  </>
                ) : roles.isError || questions.isError ? null : (
                  <p role="status">Loading questions</p>
                )}
                {roles.isError ? (
                  <p className="alert" role="alert">
                    Roles could not be loaded.
                  </p>
                ) : null}
                {questions.isError ? (
                  <p className="alert" role="alert">
                    Questions could not be loaded.
                  </p>
                ) : null}
                {audioError ? (
                  <p className="alert" role="alert">
                    {audioError}
                  </p>
                ) : null}
                {saveError ? (
                  <p className="alert" role="alert">
                    {saveError}
                  </p>
                ) : null}
                <form.Field name="index">
                  {(field) => (
                    <div className="actions">
                      {field.state.value > 0 ? (
                        <button
                          className="button button-quiet"
                          type="button"
                          onClick={() => {
                            const nextIndex = field.state.value - 1;
                            field.handleChange(nextIndex);
                            persist({ roleId: values.roleId, index: nextIndex, texts: values.texts });
                          }}
                        >
                          <ArrowLeftIcon size={20} weight="regular" aria-hidden="true" />
                          Back
                        </button>
                      ) : null}
                      {field.state.value < 5 ? (
                        <button
                          className="button button-primary"
                          type="button"
                          onClick={() => {
                            const nextIndex = field.state.value + 1;
                            field.handleChange(nextIndex);
                            persist({ roleId: values.roleId, index: nextIndex, texts: values.texts });
                          }}
                        >
                          Next
                          <ArrowRightIcon size={20} weight="regular" aria-hidden="true" />
                        </button>
                      ) : null}
                      <button
                        className="button button-accent"
                        type="submit"
                        disabled={!complete || isSubmitting}
                        aria-describedby={question && !complete ? "submit-hint" : undefined}
                      >
                        Submit answers
                      </button>
                    </div>
                  )}
                </form.Field>
                {question && !complete ? (
                  <p className="hint" id="submit-hint">
                    Each question needs text or audio before you can submit.
                  </p>
                ) : null}
                {isSubmitting ? (
                  <p className="hint" role="status">
                    Saving the interview.
                  </p>
                ) : null}
              </>
            );
          }}
        </form.Subscribe>
      </form>
    </main>
  );
}
