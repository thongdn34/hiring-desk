import { render, screen } from "@testing-library/react";
import { describe, expect, test } from "vitest";

import HomePage from "../app/page";

describe("home", () => {
  test("links to the interview and the HR desk", () => {
    render(<HomePage />);

    expect(screen.getByRole("link", { name: "Interview" })).toHaveAttribute("href", "/interview");
    expect(screen.getByRole("link", { name: "HR desk" })).toHaveAttribute("href", "/hr");
  });
});
