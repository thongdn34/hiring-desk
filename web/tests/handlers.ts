import { http, HttpResponse } from "msw";

export const PROMPTS = [
  "Tell us about a piece of work you are proud of. What was your part in it?",
  "Describe a time you had to meet a tight deadline. What did you do?",
  "Tell us about a disagreement with a colleague. How did you resolve it?",
  "Tell us about a mistake you made at work. What did you learn?",
  "How do you decide what to work on first when everything feels urgent?",
  "What have you learned recently, and how did you learn it?",
];

export const QUESTIONS = PROMPTS.map((prompt, index) => ({
  id: `Q${index + 1}`,
  position: index + 1,
  prompt,
}));

export const ROLES = [
  { id: "backend-engineer", name: "Backend Engineer" },
  { id: "sales-executive", name: "Sales Executive" },
];

export const handlers = [
  http.get("*/api/roles", () => HttpResponse.json(ROLES)),
  http.get("*/api/roles/:roleId/questions", () => HttpResponse.json(QUESTIONS)),
  http.get("*/api/interviews/current", () =>
    HttpResponse.json({ detail: "This browser has no interview." }, { status: 401 }),
  ),
];
