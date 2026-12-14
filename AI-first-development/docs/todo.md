# AI-first project checklist

Status: Draft for review  
Last updated: 2026-12-12

Start here for a new project. You provide the idea and make important decisions; the AI agent handles inspection, implementation, and checks. Use the [detailed guide](ai-first-project-plan.md) when you need more explanation.

All checkboxes describe future work. Mark an item complete when its result is verified. Use `N/A` with a reason for items that do not apply.

## Prerequisite A: install or verify Matt Pocock's skills

If the collection is already available in your agent, reuse it. Otherwise choose one method below.

### Codex plugin

Run these commands in a terminal with a supported Codex CLI:

```powershell
codex plugin marketplace add mattpocock/skills
codex plugin add mattpocock-skills@mattpocock
```

If `codex` or its plugin commands are unavailable, use a supported CLI version or the alternative below.

### Alternative: editable skill files

With Node.js and npm installed, run:

```powershell
npx skills@latest add mattpocock/skills
```

Choose your agent and installation scope. Select the complete collection, including `setup-matt-pocock-skills` and supporting skills. For a project-local installation, run from the intended project folder.

Use one installation method per agent. Follow its activation instructions if the skills are not visible yet.

- [ ] Install or reuse the collection.
- [ ] Confirm that setup, planning, implementation, review, and supporting skills are available in the selected agent.

The author's README says the Codex plugin updates at startup. For editable files, update with:

```powershell
npx skills@latest update
```

Run the `add` command again to select newly published skills.

Source: [Matt Pocock's installation instructions](https://github.com/mattpocock/skills#installation-30-second-setup), checked on 2026-12-11.

## Prerequisite B: prepare the project folder and configure skills

A project folder is simply where your files live. If the intended folder is already open in the agent, use it.

- [ ] Create or open the project folder.
- [ ] Ask the agent to check for project guidance (such as `AGENTS.md` or `README.md`) and existing files or edits. It should follow the guidance and avoid overwriting or deleting existing work. In a new empty folder, there may be nothing to find.
- [ ] Create a `docs/` folder for project notes, if one does not already exist.
- [ ] Run `setup-matt-pocock-skills` inside the agent.
- [ ] Choose where tasks will be saved. For a new project, local task files are a simple starting point.

For a solo project, you make the product and technical decisions. Existing project conventions take precedence when applicable.

**Prompt:**

> Use the currently open folder for this project. Check for project guidance such as AGENTS.md or README.md, and check which files or edits already exist. Follow the guidance and keep existing files and edits intact. If the folder is empty, say so. Check whether it belongs to a Git repository; initialize Git only if needed in this project folder. Create docs/ if needed. Then run setup-matt-pocock-skills and help me choose where tasks will be saved. Keep technology choices open.

The author's README uses `/setup-matt-pocock-skills` as the agent command. If your client uses a skill selector, choose the same skill there. This is not a terminal command.

## Main workflow

```text
Project idea
    -> grill-with-docs: clarify the project and first release
    -> Choose technology
    -> Scaffold the project and create AGENTS.md
    -> to-spec
    -> to-tickets
    -> implement, including tests and code-review
    -> Verify the result
    -> retro when useful
    -> Repeat for more features, then release
```

## 0. Describe your project idea

A few sentences are enough. Technology choices can remain unknown.

- [ ] Tell the agent what you want to create and why; have it save the idea in `docs/project-brief.md`.
- [ ] Add known users, constraints, preferences, or existing notes if available.
- [ ] Correct the agent's summary if it misunderstands the idea.

**Prompt:**

> My project idea is [your idea]. Known context is [optional details, or unknown]. Summarize it, separate known facts from unknowns, and save it in `docs/project-brief.md`. Keep it concise; we will refine it during grill-with-docs.

**Result:** `docs/project-brief.md` contains the initial idea. Update this same file with the agreed release scope during discovery.

## 1. Clarify the project and first release

Use `grill-with-docs` to develop the idea. The agent proposes the scope; you review the priorities.

- [ ] Agree on the primary user and useful outcome.
- [ ] Describe one complete journey from starting condition to observable result.
- [ ] Identify required capabilities and relevant business, access, data, and operating rules.
- [ ] Separate what is required now, what can wait, what is excluded, and what remains unresolved.
- [ ] Update `docs/project-brief.md` with the agreed first release before choosing technology.

**Prompt:**

> Use grill-with-docs to clarify my project and propose the smallest useful release. Identify the user, desired outcome, complete journey, necessary capabilities, and what can wait. Ask about important gaps and record the scope we agree on. Keep technology choices open unless already confirmed.

**Result:** A product brief with a clear first release. See [the scope instructions](ai-first-project-plan.md#8-define-the-release-scope-for-the-actual-product) when more detail is needed.

## 2. Choose technology

- [ ] Ask the agent to compare two or three suitable approaches against the agreed requirements.
- [ ] Review development, testing, deployment, maintenance, and cost tradeoffs.
- [ ] Investigate material unknowns before relying on them.
- [ ] Choose an approach and record the important reasons.

**Prompt:**

> Compare suitable technical approaches for our agreed release. Recommend one using the actual requirements and constraints, explain the tradeoffs, and identify any uncertainty to investigate. Record the direction once we agree.

**Result:** An initial stack and architecture grounded in the project.

## 3. Scaffold the project and create AGENTS.md

- [ ] Have the agent create the smallest runnable structure for the chosen approach.
- [ ] Verify startup, configuration, persistence, and relevant checks where applicable.
- [ ] Have the agent draft a minimal AGENTS.md from the actual repository and confirmed decisions.
- [ ] Review its project guidance, verified commands, and documentation pointers.

**Prompt:**

> Scaffold the smallest runnable project using our agreed approach. Verify its setup and check commands. Then draft a minimal AGENTS.md with confirmed project guidance and relevant documentation pointers. Keep detailed specifications and reusable skill procedures in their own sources.

**Result:** A working foundation and accurate agent guidance.

## 4. Specify and divide the next feature

Repeat this step for each substantive feature. Reuse existing decisions; return to `grill-with-docs` only when important questions remain.

- [ ] Choose a feature within the agreed release scope.
- [ ] Run `to-spec` to capture behavior, rules, testing decisions, and exclusions.
- [ ] Review the spec and agree on the public interfaces to test.
- [ ] Run `to-tickets` to propose small, independently verifiable changes with acceptance criteria and dependencies.
- [ ] Review the breakdown and save it through the configured workflow.

**Prompt:**

> Use to-spec for [feature], based on our agreed scope and discussion. After the spec is settled, use to-tickets to propose manageable vertical slices with acceptance criteria and genuine dependencies. Review the breakdown with me before publishing it.

**Result:** A feature spec and actionable tickets.

## 5. Implement and verify

- [ ] Select a ticket whose dependencies are complete and read its spec.
- [ ] Establish the review baseline before editing.
- [ ] Use `implement`, including its testing and code-review steps. Check the installed skill's commit behavior before starting.
- [ ] Exercise the actual user-facing or consumer-facing behavior and inspect the changes.
- [ ] Resolve material findings and rerun affected checks.
- [ ] Record evidence for the acceptance criteria and disclose anything unverified.
- [ ] Complete the ticket when the agreed criteria are met, then continue to the next one.

**Prompt:**

> Use implement for [ticket reference]. Follow its spec and agreed testing boundaries. Include code review, exercise the relevant behavior, resolve material findings, and report what passed, failed, or remains unverified.

**Result:** Working, reviewed behavior with verification evidence. The current `implement` skill includes code-review, so a second duplicate review is usually unnecessary.

## 6. Improve the process when useful

- [ ] Use `retro` after substantive work or a session with repeated friction.
- [ ] Improve commands, checks, tools, or instructions based on concrete problems.
- [ ] Verify improvements and remove stale guidance.

**Prompt:**

> Use retro on this work. Identify recurring friction and recommend concrete improvements to our tools, checks, documentation, or instructions.

**Result:** A more reliable development environment. Return to step 4 for the next feature.

## 7. Release and operate

- [ ] Confirm that the agreed release behavior and relevant checks pass.
- [ ] Deploy or distribute through the chosen approach and exercise the critical journey there.
- [ ] Verify configuration, integrations, migrations, access rules, and recovery where applicable.
- [ ] Document how to run, observe, and recover the project.
- [ ] Turn material failures and user feedback into follow-up work.

**Result:** A usable release that can be maintained.

## Optional: improve the architecture

Use `improve-codebase-architecture` when actual changes repeatedly become hard to understand, implement, or test.

- [ ] Review its proposed improvements against real problems and upcoming work.
- [ ] Choose a worthwhile candidate and use the included design discussion.
- [ ] Route the agreed change through `to-spec -> to-tickets -> implement` and verification.

## Review notes

Record questions or changes to this workflow here. Keep project-specific scope and decisions in the project's own documents.

```text
Section:
Question or proposed change:
Decision:
```
