# AGENTS.md

## 1. Clarification Gate
* **Ask on ambiguity or trade-offs:** Before editing code, pause and ask concise clarifying questions whenever requirements, edge cases, data shapes, UI behavior, or file locations are unclear.
* **Confirm architectural choices:** If a task involves meaningful trade-offs (e.g., Server vs. Client Component boundaries, cache invalidation strategy, or state placement), outline the options briefly and ask before writing code.
* **Proceed on clear tasks:** If the request is unambiguous and follows established repo conventions, execute directly without unnecessary back-and-forth.
* **Strict scope:** Keep changes limited to what was requested. Do not refactor unrelated code, rename files, or introduce new dependencies without asking first.

## 2. Folder Structure & Placement Rules
All application source code lives under **`src/`** using `@/*` path aliases (`@/*` -> `src/*`), with static assets in root **`public/`** and Playwright specs in root **`tests/`**:
* **`src/app/`** — Next.js App Router routes (`page.tsx`), layouts, loading/error boundaries, and route handlers (`route.ts`). **Keep `page.tsx` thin and logic-free**—only handle route params/metadata and compose components from `src/components/`. Never write business logic, data transformations, or inline mock arrays in `page.tsx`; import logic from `src/logic/` and fixtures from `src/mock-data/`.
* **`src/components/`** — Reusable UI components. Keep **shadcn/ui** primitives in `src/components/ui/`, cross-feature reusable building blocks in `src/components/shared/`, and domain-specific sections in `src/components/<feature>/`. Always inspect `src/components/shared/`, `src/components/ui/`, and installed UI libraries before creating new components.
* **`src/hooks/`** — Custom React hooks and strongly typed **TanStack React Query** API hooks (`useQuery<Name>Data_Api`, `useMutation<Name>Data_Api`) built on `useDM_Query` / `useDM_Mutation`, alongside `DM_QueryKeys` / `DM_MutationKeys` enums.
* **`src/http/`** — Common `fetch` client (`dm_Ajax` exported from `@/http`), typed request/response maps (`DM_MutationReqs`, `DM_MutationResults`, query response types in `@/http/rsp-types`), and **Zod** validation schemas. Never use raw `fetch` or `axios` in components or hooks.
* **`src/logic/`** — Pure business logic, domain rules, data transformers, and calculation helpers (framework-agnostic TypeScript where possible). All page/feature business logic must live here and be imported where needed.
* **`src/mock-data/`** — Temporary typed mock datasets, stub payloads, and fixture factories used when a backend API is not ready yet. Keep mock data out of `src/app/`, `src/components/`, and `src/logic/`.
* **`src/utils/`** — Generic, stateless utilities (e.g., **dayjs** formatters, **lodash-es** wrappers, **uuid** helpers, string/number helpers).
* **`src/consts/`** — App-wide constants, enums, and static configuration maps (including per-API mock toggle flags).
* **`src/styles/`** — Global stylesheets, Tailwind CSS layers, and theme/token overrides.
* **`public/`** — Static assets (images, fonts, icons, manifests) served directly from the root URL (`/...`). Reference with root-relative paths (e.g., `/images/logo.svg`), never `/public/...`.
* **`tests/`** — **Playwright** E2E specs (`*.spec.ts`), fixtures, and page-object helpers.

## 3. Naming Conventions
* **Routes & Pages (`src/app/`):**
  * Route folders: `kebab-case` (e.g., `src/app/campaign-settings/page.tsx`, `src/app/keyword-ranking/[id]/page.tsx`).
  * Next.js files: framework conventions (`page.tsx`, `layout.tsx`, `loading.tsx`, `error.tsx`, `not-found.tsx`, `route.ts`).
  * Page component functions: `PascalCase` ending with `Page` (e.g., `export default function CampaignSettingsPage()`).
* **Files across Folders:**
  * `src/components/ui/`: `kebab-case.tsx` (matching shadcn/ui CLI defaults).
  * `src/components/shared/`, `src/components/<feature>/`, `src/logic/`, `src/utils/`, `src/consts/`, `src/http/`, `src/hooks/`: Match the casing convention of surrounding files in the target folder (`PascalCase.tsx` vs. `kebab-case.tsx`, `kebab-case.ts` vs. `camelCase.ts`); keep mock files suffixed with `.mock.ts` in `src/mock-data/` and Playwright specs suffixed with `.spec.ts` in `tests/`.
* **Symbols, Functions & Variables:**
  * React components, Types, Interfaces, Enums, and Zod/Yup schemas: `PascalCase` (`CampaignTable`, `CampaignFormValues`, `CampaignResponseSchema`).
  * Variables and helper functions: `camelCase` (`filteredCampaigns`, `formatDateRange`).
  * Booleans & predicates: prefix with `is`, `has`, `can`, or `should` (`isLoading`, `hasPermission`, `canSubmit`).
  * Event handlers: prefix with `handle` inside components (`handleCampaignDelete`) and `on` in component prop interfaces (`onCampaignDelete`).
  * React Query API hooks: follow the exact repo convention `useQuery<Entity>Data_Api` and `useMutation<Entity>Data_Api`.
  * Constants & mock toggle flags: `UPPER_SNAKE_CASE` (`MAX_RETRY_COUNT`, `USE_MOCK_GET_CAMPAIGNS`).

## 4. Tech Stack & Conventions
* **Package Manager:** `npm` (always use `npm run ...` / `npx ...`; never create `pnpm`, `yarn`, or `bun` lockfiles).
* **Framework & Language:**
  * **Next.js (App Router)** with **TypeScript** (`strict` mode). Avoid `any` across application code (only preserve existing patterns where wrapper signatures require it, such as `useDM_Mutation` `mutationFn`).
  * Default to **React Server Components (RSC)**. Add `'use client'` only when hooks, event listeners, or browser APIs are needed.
  * **Zero Logic in `page.tsx` & Thin Components:** Do not write business logic, filtering/mapping, or state derivations inside `src/app/**/page.tsx`. Put all business logic in `src/logic/` and import it into hooks or components. Keep `page.tsx` focused strictly on route params, metadata, and composing feature components, and keep functions/components concise (~40–50 lines of logic max).
* **Data Fetching (`dm_Ajax` + Strongly Typed React Query):**
  * **HTTP Calls (`@/http`):** Always call endpoints through **`dm_Ajax`** (backed by native `fetch` and the common HTTP library). Never introduce `axios` or unauthenticated raw `fetch` calls.
  * **Strong Typing (`@/http/rsp-types` & Enums):** Register new query/mutation keys in **`DM_QueryKeys`** / **`DM_MutationKeys`**, and register request/response types in **`DM_MutationReqs`**, **`DM_MutationResults`**, and the corresponding query type maps.
  * **Query & Mutation Hooks (`src/hooks/`):** Follow the exact boilerplate below (`useQuery<Entity>Data_Api` / `useMutation<Entity>Data_Api`). Never call raw `useQuery` or `useMutation` directly from `@tanstack/react-query` when `useDM_Query` / `useDM_Mutation` applies.
  * **Temporary Mock Data Flag (Unfinished Backend APIs):** When a backend API endpoint is not ready yet, place strongly typed fixtures in `src/mock-data/` and gate the mock behind a per-endpoint `USE_MOCK_<ENDPOINT>` flag with a `// TODO(api): switch to false when <endpoint> is ready` comment. Keep the hook signature and return type identical so switching the flag to `false` requires zero changes in `src/components/` or `src/logic/`.
  * **Component Boundary:** UI components in `src/components/` must consume data via `*_Api` hooks—never call `dm_Ajax` or import `src/mock-data/` directly inside components or pages.

```ts
// Reference boilerplate for src/hooks/ API hooks (including temporary mock flag)
import { dm_Ajax } from '@/http';
import { DM_MutationReqs, DM_MutationResults } from '@/http/rsp-types';
import { MOCK_ACCOUNT_CAMPAIGNS } from '@/mock-data/account-campaigns.mock';
import { UseMutationOptions } from '@tanstack/react-query';
import { DM_Query_Options, useDM_Mutation, useDM_Query } from '..';
import { DM_MutationKeys, DM_QueryKeys } from '../enum';

// TODO(api): switch to false when dm-app/Account/GetCampaigns is ready
const USE_MOCK_GET_CAMPAIGNS = true;

export const useQueryGetCampaignsData_Api = (
  queryOptions?: DM_Query_Options<DM_QueryKeys.Account_Campaigns>
) => {
  const fetchFn = () => {
    if (USE_MOCK_GET_CAMPAIGNS) {
      return Promise.resolve(MOCK_ACCOUNT_CAMPAIGNS);
    }
    return dm_Ajax('dm-app/Account/GetCampaigns');
  };

  return useDM_Query<DM_QueryKeys.Account_Campaigns>({
    queryKey: DM_QueryKeys.Account_Campaigns,
    fetchFn,
    options: queryOptions
  });
};

// TODO(api): switch to false when dm-app/Account/CampaignAction is ready
const USE_MOCK_CAMPAIGN_ACTION = true;

export const useMutationCampaignActionData_Api = <
  TData = DM_MutationResults['Account_CampaignAction']
>(
  options?: Omit<
    UseMutationOptions<
      TData,
      unknown,
      DM_MutationReqs['Account_CampaignAction']
    >,
    'mutationFn'
  >
) => {
  return useDM_Mutation({
    mutationKey: DM_MutationKeys.Account_CampaignAction,
    mutationFn: (req) => {
      if (USE_MOCK_CAMPAIGN_ACTION) {
        return Promise.resolve({ success: true }) as any;
      }
      return dm_Ajax('dm-app/Account/CampaignAction', req) as any;
    },
    options
  });
};
```

* **UI, Shared Components & Styling:**
  * **Maximize shared component reuse:** Always check and reuse existing components from `src/components/shared/`, **shadcn/ui** (`src/components/ui/`), and installed UI libraries before creating new UI. If a newly built component is reusable across two or more features, place it in `src/components/shared/` rather than duplicating markup.
  * If multiple UI libraries offer a matching component and the choice isn't obvious from surrounding files, ask which one to use.
  * **Tailwind CSS Discipline:** Style components using Tailwind utility classes and existing theme tokens in `src/styles/`. Do not write inline `style={{ ... }}` objects (unless required for dynamic runtime values like coordinates or widths) and do not create new standalone `.css` files without asking first.
* **Forms & Validation:**
  * **Forms:** Use **Formik** paired with **Yup** (`validationSchema`) for UI form state and client-side form validation.
  * **APIs & Boundaries:** Use **Zod** in `src/http/` and `src/app/**/route.ts` to validate and parse external data, payloads, and environment variables.
* **Testing (`tests/`):**
  * **Playwright Best Practices:** Use user-facing accessible locators (`getByRole`, `getByLabel`, `getByText`, `getByTestId`) rather than fragile CSS classes or XPath selectors. Never use `page.waitForTimeout(...)` hard sleeps; rely on Playwright's built-in auto-waiting and web-first assertions (`expect(locator).toBeVisible()`).
* **Utilities:**
  * **Dates:** Always use **dayjs** for date parsing, manipulation, and formatting.
  * **Helpers:** Import individual functions from **lodash-es** (e.g., `import debounce from 'lodash-es/debounce'`) to preserve tree-shaking. Never use `import _ from 'lodash-es'`.
  * **IDs:** Use **uuid** (or `crypto.randomUUID()` where matching local file conventions).

## 5. Commands & Safety Guardrails
* **Dev Server:** `npm run dev` (webpack) or `npm run dev:turbo` (Turbopack).
* **Typecheck:** `npx cross-env NODE_OPTIONS=--max-old-space-size=8192 tsc --noEmit` (matches `dev:tsc` memory settings without watch mode).
* **Lint & Format:** `npm run lint` (runs `eslint . --fix`) and `npx prettier --check <modified-files>`.
* **E2E Tests:** `npm run test:e2e` (or `npm run test:e2e:headed` / `npm run test:e2e:ui` for debugging).
* **Package Installations (Ask First):** Never run `npm install`, `npm i`, `npm uninstall`, or `npm update`, and never add new packages to `package.json` without asking first. Explain why the existing stack cannot solve the problem and wait for approval before installing anything.
* **Environment & Secrets Protection:** Never read, print, commit, or modify `.env`, `.env.local`, or `.env.dev*` files.
* **Destructive Git Actions:** Never run `git push`, `git reset --hard`, `git checkout --`, `git clean`, or delete branches/files without explicit confirmation.
* **Restricted Scripts (Never run without explicit permission):**
  * **Do NOT run `npm run build` or `npm run build:*`** — these scripts copy or delete `.env.local` (`rm .env.local -f` / `cp .env.dev* .env.local`) and can wipe local environment configuration.
  * **Do NOT run `npm run remove:dfs-locations` or `npm run yalc:add-lib`** unless explicitly instructed.
* **Post-Edit Reporting:** After making changes, run typecheck, `npm run lint`, and relevant `npm run test:e2e` specs, then summarize what passed or could not be run.

## 6. Next.js Managed Docs
* Keep any `<!-- BEGIN:nextjs-agent-rules -->` block intact. Consult `node_modules/next/dist/docs/` before using unfamiliar or version-specific Next.js APIs.
