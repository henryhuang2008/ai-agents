# AGENTS.md

## Workflow

- Ask concise clarifying questions when requirements, edge cases, data shapes, UI behavior, or file locations are materially unclear; otherwise follow existing conventions.
- For meaningful architecture trade-offs, briefly state the options and confirm the preferred approach.
- Stay within the requested scope. Do not rename files, add dependencies, or refactor unrelated code without approval.
- Before unfamiliar or version-specific Next.js APIs, consult `node_modules/next/dist/docs/`. Preserve any `<!-- BEGIN:nextjs-agent-rules -->` block exactly.

## Project layout

Application source lives in `src/` with `@/* -> src/*`; static assets belong in `public/`, and Playwright specs belong in `tests/`.

| Area | Responsibility |
| --- | --- |
| `src/app/` | App Router routes, layouts, loading/error boundaries, and route handlers |
| `src/components/` | Reusable UI: `ui/` for shadcn, `shared/` for cross-feature components, `<feature>/` for domain components |
| `src/hooks/` | Custom hooks and typed TanStack Query wrappers |
| `src/http/` | Common `dm_Ajax` client, API request/response types, and Zod schemas |
| `src/logic/` | Framework-agnostic business rules, transformations, and calculations |
| `src/mock-data/` | Typed temporary fixtures and mock payloads |
| `src/utils/` | Generic stateless helpers |
| `src/consts/` | Constants, enums, static maps, and mock toggle flags |
| `src/styles/` | Global styles, Tailwind layers, and theme tokens |
| `public/` | Static assets referenced as `/images/logo.svg`, never `/public/...` |

Keep `page.tsx` focused on route params, metadata, and composing components. Put business logic in `src/logic/` and keep route/component functions concise.

## Naming

- Follow existing local naming conventions; use Next.js framework filenames for routes.
- Route folders use `kebab-case`; page functions end in `Page`.
- Component files in `src/components/ui/` use `kebab-case.tsx`.
- Mock fixtures end in `.mock.ts`; Playwright specs end in `.spec.ts`.
- API hooks use `useQuery<Entity>Data_Api` or `useMutation<Entity>Data_Api`.
- Constants and mock flags use `UPPER_SNAKE_CASE`.

## Implementation conventions

- Use npm only. Run scripts with `npm run ...` or `npx ...`; do not create pnpm, yarn, or bun lockfiles.
- Use Next.js App Router with strict TypeScript. Avoid `any`; preserve existing wrapper patterns only where required.
- Default to Server Components. Add `'use client'` at boundaries that need client-side hooks, event handlers, or browser APIs.
- Check existing shared, shadcn, and installed UI components before adding a new component. Place reusable cross-feature UI in `src/components/shared/`.
- Use Tailwind utilities and existing theme tokens. Avoid inline `style` objects except for dynamic runtime values. Do not create standalone CSS files without approval.
- Use Formik with Yup for form state and UI validation. Use Zod to validate external data, route-handler payloads, and environment variables.
- Use dayjs for dates, individual `lodash-es` imports for helpers, and uuid or `crypto.randomUUID()` for IDs.

## Performance

- Use Suspense with meaningful fallbacks for slow or streaming content.
- Dynamically load heavy, non-critical components when it improves loading.
- Use `next/image` with appropriate dimensions or `fill`, and `sizes` for responsive images; prioritize only critical images.

## Data fetching

- Prefer Server Components for initial server-rendered data; use React Query for client-side caching, refetching, polling, or mutations when needed.
- Follow existing API hooks: client components consume data through `*_Api` hooks using `useDM_Query` / `useDM_Mutation` and `dm_Ajax` from `@/http`, not raw `fetch` or `axios`.
- Server Components should follow an existing server-safe data-fetching pattern without calling client hooks. If none exists, ask before choosing one.
- For React Query APIs, register keys in `DM_QueryKeys` / `DM_MutationKeys` and request/response types in the corresponding API type maps.
- Keep secrets server-side, enforce authorization at server boundaries, and avoid caching user-specific data where it could be shared across users.
- For unfinished endpoints, keep typed fixtures in `src/mock-data/`, gate each endpoint with `USE_MOCK_<ENDPOINT>`, and add `// TODO(api): switch to false when <endpoint> is ready` beside the flag.
- Keep mock and real hook signatures and return types identical; pages and components must not import fixtures directly.

## Testing

- Use Playwright user-facing locators: `getByRole`, `getByLabel`, `getByText`, or `getByTestId`.
- Prefer Playwright auto-waiting and web-first assertions. Never use `page.waitForTimeout(...)`.

## Commands

- Development: `npm run dev` or `npm run dev:turbo`
- Typecheck: `npx cross-env NODE_OPTIONS=--max-old-space-size=8192 tsc --noEmit`
- Lint/format: `npm run lint` (auto-fixes files); `npx prettier --check <modified-files>`
- E2E: `npm run test:e2e`, `npm run test:e2e:headed`, or `npm run test:e2e:ui`

After edits, run typecheck, lint, and relevant E2E specs; report passing checks and unavailable checks.

## Safety

- Never read, print, commit, or modify `.env`, `.env.local`, or `.env.dev*` files.
- Package changes require approval. Never run install, uninstall, or update commands or edit `package.json` dependencies without approval.
- Never run `git push`, `git reset --hard`, `git checkout --`, `git clean`, or delete branches/files without approval.
- Never run `npm run build` or `npm run build:*`; these scripts may overwrite `.env.local`.
- Never run `npm run remove:dfs-locations` or `npm run yalc:add-lib` unless explicitly instructed.
