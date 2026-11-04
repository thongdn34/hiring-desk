"use client";

import { useForm } from "@tanstack/react-form";
import { useQuery } from "@tanstack/react-query";
import { createColumnHelper, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { ArrowClockwiseIcon } from "@phosphor-icons/react/ssr";
import { useEffect, useState } from "react";

type Role = { id: string; name: string };
type Suggestion = { score: number; reason: string | null };
type Job = {
  id: string;
  status: string;
  attempts: number;
  last_error: string | null;
  suggestion: Suggestion | null;
};
type LatestOverride = { score: number; reason: string; created_at: string };
type Answer = {
  id: string;
  question_id: string;
  version: number;
  prompt: string;
  guide: string;
  counts: boolean;
  kind: string;
  body_text: string | null;
  audio_url: string | null;
  job: Job | null;
  override: LatestOverride | null;
};
type Candidate = { id: string; pack_id?: string | null; created_at: string; answers: Answer[] };

const columnHelper = createColumnHelper<Answer>();

const COLUMN_CLASS: Record<string, string> = {
  question_id: "col-question",
  version: "col-version",
  counts: "col-counts",
  prompt: "col-prompt",
  guide: "col-guide",
  answer: "col-answer",
  status: "col-status",
  suggestion: "col-suggestion",
  override: "col-override",
  actions: "col-actions",
};

const STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  scored: "Scored",
  failed: "Failed",
  needs_a_person: "Needs a person",
};

function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status;
}

function formatWhen(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
    timeZoneName: "short",
  }).format(date);
}

function mediaUrl(path: string): string {
  return path.startsWith("/api/") ? path : `/api${path}`;
}

function OverrideForm({ answerId, onSaved }: { answerId: string; onSaved: () => void }) {
  const form = useForm({
    defaultValues: { score: "", reason: "" },
    onSubmit: async ({ value }) => {
      const response = await fetch(`/api/hr/answers/${answerId}/override`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ score: Number(value.score), reason: value.reason.trim() }),
      });
      if (response.ok) onSaved();
    },
  });

  return (
    <form
      className="override-form"
      onSubmit={(event) => {
        event.preventDefault();
        void form.handleSubmit();
      }}
    >
      <form.Field name="score">
        {(field) => (
          <>
            <label htmlFor={`score-${answerId}`}>Score</label>
            <select
              id={`score-${answerId}`}
              value={field.state.value}
              onChange={(event) => field.handleChange(event.target.value)}
            >
              <option value="">Select</option>
              <option value="1">1</option>
              <option value="2">2</option>
              <option value="3">3</option>
              <option value="4">4</option>
            </select>
          </>
        )}
      </form.Field>
      <form.Field name="reason">
        {(field) => (
          <>
            <label htmlFor={`reason-${answerId}`}>Reason</label>
            <textarea
              id={`reason-${answerId}`}
              value={field.state.value}
              onChange={(event) => field.handleChange(event.target.value)}
            />
          </>
        )}
      </form.Field>
      <form.Subscribe selector={(state) => state.values}>
        {(values) => (
          <button
            className="button button-accent"
            type="submit"
            disabled={!["1", "2", "3", "4"].includes(values.score) || values.reason.trim() === ""}
          >
            Save override
          </button>
        )}
      </form.Subscribe>
    </form>
  );
}

function VersionTable({
  answers,
  caption,
  onRetry,
  onSaved,
}: {
  answers: Answer[];
  caption: string;
  onRetry: (jobId: string) => void;
  onSaved: () => void;
}) {
  const columns = [
    columnHelper.accessor("question_id", { header: "Question" }),
    columnHelper.accessor("version", { header: "Version" }),
    columnHelper.accessor("counts", {
      header: "Counts",
      cell: (info) => (info.getValue() ? "Counts" : "Earlier version"),
    }),
    columnHelper.accessor("prompt", { header: "Prompt" }),
    columnHelper.accessor("guide", { header: "Guide" }),
    columnHelper.display({
      id: "answer",
      header: "Answer",
      cell: ({ row }) =>
        row.original.audio_url ? (
          <div className="answer-audio">
            <audio controls src={mediaUrl(row.original.audio_url)} />
          </div>
        ) : (
          <p className="answer-text">{row.original.body_text}</p>
        ),
    }),
    columnHelper.display({
      id: "status",
      header: "Status",
      cell: ({ row }) => {
        const job = row.original.job;
        if (!job) return null;
        return (
          <div className="cell-stack">
            <span className="status" data-status={job.status}>
              {statusLabel(job.status)}
            </span>
            {job.last_error ? <span>{job.last_error}</span> : null}
          </div>
        );
      },
    }),
    columnHelper.display({
      id: "suggestion",
      header: "Suggestion",
      cell: ({ row }) => {
        const suggestion = row.original.job?.suggestion;
        if (!suggestion) return null;
        return (
          <p className="score-line">
            <span className="score">{suggestion.score}</span>
            <span>{suggestion.reason ?? ""}</span>
          </p>
        );
      },
    }),
    columnHelper.display({
      id: "override",
      header: "Override",
      cell: ({ row }) => {
        const latest = row.original.override;
        if (!latest) return null;
        return (
          <p className="score-line">
            <span className="score">{latest.score}</span>
            <span>{latest.reason}</span>
          </p>
        );
      },
    }),
    columnHelper.display({
      id: "actions",
      header: "Actions",
      cell: ({ row }) => {
        const job = row.original.job;
        if (!job) return null;
        return (
          <div className="cell-actions">
            {row.original.counts && job.status === "failed" ? (
              <button className="button button-quiet" type="button" onClick={() => onRetry(job.id)}>
                Retry
              </button>
            ) : null}
            {row.original.counts ? <OverrideForm answerId={row.original.id} onSaved={onSaved} /> : null}
          </div>
        );
      },
    }),
  ];
  const table = useReactTable({ data: answers, columns, getCoreRowModel: getCoreRowModel() });

  return (
    <div className="table-wrap">
      <table className="board-table">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          {table.getHeaderGroups().map((group) => (
            <tr key={group.id}>
              {group.headers.map((header) => (
                <th key={header.id} scope="col" className={COLUMN_CLASS[header.column.id]}>
                  {flexRender(header.column.columnDef.header, header.getContext())}
                </th>
              ))}
            </tr>
          ))}
        </thead>
        <tbody>
          {table.getRowModel().rows.map((row) => (
            <tr key={row.id}>
              {row.getVisibleCells().map((cell) => (
                <td key={cell.id} className={COLUMN_CLASS[cell.column.id]}>
                  {flexRender(cell.column.columnDef.cell, cell.getContext())}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function HrDesk() {
  const [signedIn, setSignedIn] = useState(false);
  const [roleId, setRoleId] = useState("");
  const [sessionError, setSessionError] = useState<string | null>(null);

  const roles = useQuery({
    queryKey: ["hr-roles"],
    enabled: signedIn,
    queryFn: async () => {
      const response = await fetch("/api/hr/roles", { credentials: "include" });
      if (!response.ok) throw new Error("roles");
      return (await response.json()) as Role[];
    },
  });
  const board = useQuery({
    queryKey: ["hr-board", roleId],
    enabled: signedIn && roleId !== "",
    queryFn: async () => {
      const response = await fetch(`/api/hr/roles/${roleId}/board`, { credentials: "include" });
      if (!response.ok) throw new Error("board");
      return (await response.json()) as { candidates: Candidate[] };
    },
  });

  useEffect(() => {
    if (!roleId && roles.data?.[0]) setRoleId(roles.data[0].id);
  }, [roleId, roles.data]);

  async function signIn() {
    const response = await fetch("/api/hr/session", { method: "POST", credentials: "include" });
    if (!response.ok) {
      setSessionError("Sign-in failed.");
      return;
    }
    setSessionError(null);
    setSignedIn(true);
  }

  async function retry(jobId: string) {
    const response = await fetch(`/api/hr/jobs/${jobId}/retry`, {
      method: "POST",
      credentials: "include",
    });
    if (response.ok) await board.refetch();
  }

  const candidates = board.data?.candidates ?? [];

  return (
    <main id="content" className="page page-hr">
      <div className="hr-chrome">
      <div className="page-intro">
        <h1>HR desk</h1>
        <p>Review the answers that count, then record a score when the model needs a person.</p>
      </div>
      <div className="session-bar">
        <p className="session-label">Mock sign-in</p>
        {signedIn ? (
          <p className="session-state" role="status">
            Signed in
          </p>
        ) : (
          <button className="button button-accent" type="button" onClick={() => void signIn()}>
            Sign in
          </button>
        )}
      </div>
      {sessionError ? (
        <p className="alert" role="alert">
          {sessionError}
        </p>
      ) : null}
      <div className="toolbar">
        <div className="field">
          <label htmlFor="hr-role">Role</label>
          <select
            className="control"
            id="hr-role"
            value={roleId}
            onChange={(event) => setRoleId(event.target.value)}
          >
            {(roles.data ?? []).map((role) => (
              <option key={role.id} value={role.id}>
                {role.name}
              </option>
            ))}
          </select>
        </div>
        <button className="button button-quiet" type="button" onClick={() => void board.refetch()}>
          <ArrowClockwiseIcon size={20} weight="regular" aria-hidden="true" />
          Refetch
        </button>
      </div>
      {roles.isError ? (
        <p className="alert" role="alert">
          Roles could not be loaded.
        </p>
      ) : null}
      {board.isError ? (
        <p className="alert" role="alert">
          The board could not be loaded.
        </p>
      ) : null}
      {signedIn && roleId && board.isPending ? <p role="status">Loading the board.</p> : null}
      {signedIn && board.isSuccess && candidates.length === 0 ? (
        <p className="empty">No candidates for this role yet.</p>
      ) : null}
      </div>
      <div className="hr-board">
      {candidates.map((candidate) => {
        const label = candidate.pack_id || candidate.id;
        return (
        <section className="candidate" key={candidate.id} aria-labelledby={`candidate-${candidate.id}`}>
          <div className="candidate-head">
            <h2 id={`candidate-${candidate.id}`}>{label}</h2>
            <p className="meta">
              <time dateTime={candidate.created_at}>{formatWhen(candidate.created_at)}</time>
            </p>
          </div>
          <VersionTable
            answers={candidate.answers}
            caption={`Answers for ${label}`}
            onRetry={(jobId) => void retry(jobId)}
            onSaved={() => void board.refetch()}
          />
        </section>
        );
      })}
      </div>
    </main>
  );
}
