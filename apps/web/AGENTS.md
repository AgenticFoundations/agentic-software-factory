# Web

React, strict TypeScript, Vite and pnpm. Use MUI with Material icons, Tailwind for layout, TanStack Router for file routes and TanStack Query for REST server state. Generate REST hooks and Zod schemas from the control plane's OpenAPI document with Orval.

Use assistant-ui and its Markdown renderer for runtime chat. Project content stays in the project runtime. Agent interactions and preview URLs must come from the runtime's contract.

Use the official MUI MCP for component documentation when available.

## Code rules

- `pnpm check` must pass: types, lint, format, dead code (knip), duplication (jscpd), vulnerabilities, tests (80% coverage) and the production build. `pnpm fix` autofixes lint and formatting.
- Satisfy a rule instead of suppressing it. A suppression is allowed only temporarily, with a description and a TODO linking its ticket.
- Import with `@/` paths, never relative ones. Use named exports; only config files export a default.
- Route files only declare routes; components live outside `src/routes`.
- Tests mock the network with MSW; any request without a handler fails the test.

## Styling

- `src/theme.ts` is the only place visual values are defined: colors, typography, shape. Light and dark schemes are both required; a theme test enforces WCAG AA contrast for every color.
- MUI owns appearance (components, `Typography` variants, palette props). Tailwind owns layout only (flex, grid, gap, spacing, sizing, breakpoints); its color tokens map to the theme, and its default colors, font sizes, radii and shadows are removed.
- Never restyle a component on one page. A repeated variation becomes a theme variant or component override.
- Every page renders inside the root route's app shell; pages provide only their content and one `h1`.
- Color roles: primary (teal) for actions, links, focus and selection; secondary (orchid) only for agents and agent-generated content; success, warning, error and info only for status, always with an icon and label.
- Target mix on any screen: about 85% neutrals, 10% teal, 3% orchid, 2% status colors. A screen that drifts far from it needs a design reason.
