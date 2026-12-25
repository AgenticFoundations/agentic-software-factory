# Web

React, strict TypeScript, Vite and pnpm. Use MUI with Material icons, Tailwind for layout, TanStack Router for file routes and TanStack Query for REST server state. REST hooks are generated with Orval from the control plane's OpenAPI document and the project runtime's (its public routes, at their forwarded paths); after an API change, run `pnpm generate:api` and commit `src/api/generated` (`make check` fails while it is stale).

Use assistant-ui and its Markdown renderer for runtime chat. Project content stays in the project runtime. The UI reaches runtimes, agents and previews only through the control plane's `/runtime/*` forward, never a runtime, sandbox or preview origin directly.

Use the official MUI MCP for component documentation when available.

## Code rules

- `pnpm check` must pass; `pnpm fix` autofixes lint and formatting.
- A suppression is allowed only temporarily, with a description and a TODO linking its ticket.
- Pages and their parts live in `src/components`; route files only wire a path to a component.
- Every API call handles loading and error states, not only success. A route's required data loads in its `loader`, with `pendingComponent` and `errorComponent`; paged lists and runtime data polled while the project runs may query in the component.
- Forms use react-hook-form with the zod schemas Orval generates from the API; add only user-facing messages and input clean-up on top.

## Styling

- `src/theme.ts` defines every visual value: colors, typography, shape, spacing and breakpoints. Light and dark schemes are both required; a test checks text and intent colors against WCAG AA on both backgrounds.
- MUI owns appearance (components, `Typography` variants, palette props). Tailwind does layout (flex, grid, gap, spacing, sizing, breakpoints) and may apply the theme's color tokens to backgrounds and borders; its spacing unit and breakpoints are the theme's, so `p-2` and `sx={{ p: 2 }}` match.
- Never restyle a component on one page. A repeated variation becomes a theme variant or component override.
- Every page renders inside the root route's app shell and has exactly one `h1`.

Design guidance (reviewed, not enforced by tools):

- Color roles: primary (teal) for actions, links, focus and selection; secondary (orchid) only for agents and agent-generated content; success, warning, error and info only for status, always with an icon and label. Error also marks destructive actions.
- Avatar variants carry meaning: rounded for projects (the default), square for the ASF brand mark (inverted tile), circular for agents.
- Target mix on any screen: about 85% neutrals, 10% teal, 3% orchid, 2% status colors. A screen that drifts far from it needs a design reason.
