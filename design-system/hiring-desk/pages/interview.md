# Interview Page Overrides

> **PROJECT:** Hiring Desk
> **Page Type:** Multi-step form

> Rules in this file override `design-system/hiring-desk/MASTER.md`.

## Page-Specific Rules

- One question on screen. Progress text is `Question n of 6`, with a decorative 6-step meter.
- Step marks are not buttons. Back and Next are the only movers.
- The question prompt is the only `h2`. Do not put other prompts in headings.
- Submit stays disabled until every question has text or audio. Say why next to the button.
- Errors use `role="alert"`. Saving uses `role="status"` and does not rename **Submit answers**.
- No shadows, no hover translate, 2px radius. Accent text is black on `#EA580C`.
- Control borders are `#0F766E` so the boundary clears 3:1. Master border `#99F6E4` is too faint for inputs.
- Max width 40rem. Sticky header is offset with `scroll-padding-top`.
