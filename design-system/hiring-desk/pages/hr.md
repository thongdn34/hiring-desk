# HR Desk Page Overrides

> **PROJECT:** Hiring Desk
> **Page Type:** Review board

> Rules in this file override `design-system/hiring-desk/MASTER.md`.

## Page-Specific Rules

- Dense review table. The page itself does not scroll sideways; the table region does (`overflow-x: auto`).
- Cell padding stays on the 8px grid. Status is a text label plus a border. Color is never the only signal.
- **Mock sign-in** stays visible before and after the session. The sign-in control is **Sign in**.
- Row actions keep the names **Retry**, **Score**, **Reason**, and **Save override**.
- Audio answers use a native `audio` element with `controls`. No autoplay.
- No shadows, no hover translate, 2px radius. Accent text is black on `#EA580C`.
- Control borders are `#0F766E`. Master border `#99F6E4` remains the soft row rule only.
- The review table uses the full viewport width. The sign-in controls stay in a 1280px band above it.
