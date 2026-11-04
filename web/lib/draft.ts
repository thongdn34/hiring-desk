export type InterviewDraft = {
  roleId: string;
  index: number;
  texts: string[];
};

const KEY = "hd-interview-draft";

export function loadDraft(): InterviewDraft | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as InterviewDraft;
    if (!Array.isArray(parsed.texts) || parsed.texts.length !== 6) return null;
    return {
      roleId: String(parsed.roleId ?? ""),
      index: Number.isInteger(parsed.index) ? parsed.index : 0,
      texts: parsed.texts.map((text) => String(text ?? "")),
    };
  } catch {
    return null;
  }
}

export function saveDraft(draft: InterviewDraft): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(KEY, JSON.stringify(draft));
}
