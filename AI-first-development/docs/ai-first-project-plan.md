# AI-first development guide: from an idea to a deployed project

Status: Reusable guide, draft for review  
Last updated: 2026-12-12  
Audience: Developers using AI agents to plan, build, verify, and operate real projects

## 1. Purpose and how to use this guide

For the short, actionable version, start with [todo.md](todo.md). This guide provides detail when a step needs more explanation.

Use this guide when starting a real project with AI assistance, including projects whose technology stack and repository structure are initially unknown. Discover the requirements before choosing frameworks, creating application folders, or writing stack-specific agent instructions.

Apply the workflow to the project supplied by the user. Discover its domain, intended outcome, and delivery model from that input. Language, framework, infrastructure, and workflow preferences are inputs to discovery; distinguish preferences from mandatory constraints.

Before using a skill, install or verify Matt Pocock's skills in the selected agent. Reuse an existing installation when it is available to the project. For a project-local installation, create or select an empty root first if required. Follow the installation method's activation instructions. Configure the repository with `setup-matt-pocock-skills` after selecting its project folder and before invoking the other engineering skills.

For each new project, complete the project folder and skill-configuration prerequisites in section 4 first. Then follow the main workflow:

1. Capture a rough project idea using Step 0 below and save it in `docs/project-brief.md`.
2. Follow discovery, then choose technology and scaffold the project.
3. Create project-specific artifacts in that project's configured locations. This guide is the procedure; the resulting brief, decisions, specs, and tickets describe the project.
4. Repeat the feature cycle until the agreed release scope is complete.
5. Apply the release and operation steps appropriate to the product.

Use the prompts as templates and replace bracketed placeholders. Adjust the depth of each step to the change's uncertainty and impact. Artifact paths mentioned below are examples; use established repository conventions or the destinations configured during setup.

### Step 0: capture the initial project input

Purpose: give discovery a concrete starting point. A few sentences about what the user wants to create are sufficient. A formal project description, completed requirements, and technology decisions are not prerequisites.

1. The user describes the idea in their own words or supplies existing notes.
2. The agent summarizes the intended project, separating supplied facts, preferences, and unknowns. Resolve only enough ambiguity to identify the intended project; leave detailed questioning to `grill-with-docs`.
3. Save the summary in `docs/project-brief.md`. Discovery refines this file with the agreed users, requirements, constraints, and first release scope.

Complete when `docs/project-brief.md` contains a rough idea that the user has had a chance to correct. Unknown users, capabilities, constraints, or technologies can remain unknown.

The following template is optional. Only the project idea is required to begin. Omit other fields or write `unknown` when they are undecided.

```text
Project idea: [describe what you want to create]
Problem or desired outcome: [optional]
Intended users or consumers: [optional]
Existing code or starting point: [optional]
Essential capabilities: [optional]
Mandatory constraints: [optional]
Technology preferences: [optional; leave undecided if unknown]
Budget, deadline, or operating requirements: [optional]
Questions or uncertainties: [optional]
```

Use `docs/project-brief.md` as the durable input to discovery. The opening prompt in section 5 and complete starting prompt in section 15 refer to this file. Update the same brief as decisions are confirmed.

### Intake prompt

> Help me capture the initial input for a new project. My rough idea is [idea or existing notes]. Summarize what I want to create and separate known facts, preferences, and unknowns. Save it in `docs/project-brief.md`. Ask only the questions needed to identify the project; leave detailed requirements and technology decisions for grill-with-docs.

## 2. Delivery objectives

The workflow should produce:

- A clear product goal and bounded release scope.
- Technology and architecture decisions supported by requirements and evidence.
- A runnable repository with accurate agent guidance and repeatable checks.
- Reviewable changes that deliver complete, observable behavior.
- Verification evidence tied to the agreed requirements.
- A deployed product with an operating and recovery procedure appropriate to its needs.
- An environment that improves when recurring development friction is discovered.

Success means delivering useful, verified behavior with manageable rework, defects, and maintenance costs. Generated code volume is not a success metric.

## 3. Overall workflow

```text
Install or verify the skills (environment prerequisite)
    -> Prepare the project folder and run repository-specific setup (project prerequisite)
    -> Begin the main project workflow
    -> Capture the initial project input (Step 0)
    -> Discover the product and constraints with grill-with-docs
    -> Agree on the first release scope using section 8
    -> Compare technologies and investigate important unknowns
    -> Choose and record the initial architecture
    -> Scaffold the smallest runnable application
    -> Inspect it and create a minimal AGENTS.md
    -> Deliver the first feature through the feature cycle
    -> Deploy, evaluate, and repeat
```

The repeating feature cycle is:

```text
grill-with-docs, when questions remain
    -> to-spec
    -> to-tickets
    -> implement, including relevant testing and code-review
    -> Exercise the application and resolve findings
    -> retro
```

Avoid repeating an interview when the existing conversation already resolves the feature. Use the full cycle for substantive features or uncertain changes. For a small correction with clear behavior, use a focused implementation, verification, and review path; create separate planning artifacts only when they add value.

## 4. Prerequisites: prepare the project folder and configure the skills

This phase establishes the repository prerequisites for the engineering workflow. Skill installation makes the commands available; repository setup supplies the project-specific context they need. Complete both before using `grill-with-docs` or the other engineering skills. A rough idea and an empty project root can be prepared beforehand.

### Installation instructions

Follow [prerequisite A in the checklist](todo.md#prerequisite-a-install-or-verify-matt-pococks-skills) for the exact installation commands. It covers the Codex plugin method, the editable-file alternative, installation scope, updates, and verification. Choose one method per agent.

After installation, follow the short [project-folder setup checklist and prompt](todo.md#prerequisite-b-prepare-the-project-folder-and-configure-skills). Open or create the intended folder, have the agent check existing guidance and Git, then run `setup-matt-pocock-skills`. For a solo project, the user makes the product and technical decisions.

### Work

1. Create or select the project folder, initialize Git if needed, and create `docs/` if it does not exist.
2. Verify that the prerequisite skill installation is available to this repository. If not, complete installation and activation using one supported method, including the supporting skills.
3. Run `setup-matt-pocock-skills` before the other engineering skills.
4. Configure where task records will be stored. Use an existing work-management service or local ticket files according to the user's preference. Store the project brief and relevant decisions in `docs/`.
5. Keep credentials out of version control and use the selected stack's normal configuration mechanism once it is known.

The project does not need framework folders or an `AGENTS.md` to begin the discovery conversation. Existing organization or personal instructions still apply.

### Complete when

- The project folder and Git repository exist.
- The skills are available and their documentation and ticket destinations are configured.
- Discovery can begin without assuming an implementation stack.

## 5. Discover the project with grill-with-docs

Use `grill-with-docs` to develop the rough project input from Step 0 into a clearer brief, requirements, and constraints. Explicitly tell it that technology choices are undecided. If the initial idea is already in the conversation, use it directly without asking the user to prepare another document.

### Questions to resolve

| Area | Questions |
| --- | --- |
| Problem | Who experiences the problem? What do they do today? Why would this application help? |
| Users | Who will use or consume the result? What is their first useful interaction with it? |
| First outcome | What is the smallest useful behavior we can demonstrate? What is deliberately excluded? |
| Collaboration | Does this project require shared access? If so, what access rules are needed? |
| Data | What information is stored? What relationships, lifecycle rules, and privacy needs matter? |
| Interaction | What interfaces does this project need: a UI, an API, a command, a library interface, or another mechanism? |
| Operations | Where might it run? What budget, availability, backup, and support expectations apply? |
| Development | Which technologies can the team maintain? What expertise and local tooling are available? |
| Constraints | Are there required integrations, organizational standards, deadlines, or hosting limitations? |

### Expected outputs

- A short product brief describing users, the problem, and the smallest useful release.
- An agreed first release scope, using the process in section 8, before technology selection.
- A list of constraints and unresolved questions.
- A glossary where terminology needs clarification.
- Architecture decision records for consequential decisions as they are actually made.

Use the destinations selected during setup. Documentation should explain decisions and useful domain knowledge, rather than repeat the entire conversation.

### Complete when

The product owner and agent can describe the first user journey, its success conditions, and the constraints that will influence technology selection. Important unknowns are explicit rather than silently guessed.

### Opening prompt

> Use grill-with-docs to develop [initial project input from Step 0, or the idea already in this conversation]. Begin with its purpose, intended users or consumers, and smallest useful outcome. Discover missing requirements through questions. Treat the domain, capabilities, technology, and repository layout as undecided except for explicitly confirmed inputs. Resolve the questions that affect technology selection, record consequential decisions, and keep unresolved questions explicit. Keep this phase focused on discovery before scaffolding.

## 6. Select technology using evidence

The objective is a suitable, understandable stack. Framework popularity and familiarity to the agent are not sufficient reasons.

### Selection process

1. Summarize the requirements that materially affect the stack.
2. Propose two or three viable approaches, with concrete tradeoffs.
3. Check current primary documentation for capabilities or limitations that determine the choice.
4. Investigate a material uncertainty with a small disposable experiment if documentation alone is insufficient.
5. Recommend one approach and explain its operating and maintenance costs.
6. Agree on the initial choice and record the reasons, alternatives, and conditions that would justify revisiting it.

### Derive the candidates from the project

Determine what form the project needs to take before proposing a stack. Compare approaches that directly support the user's intended outcome, interfaces, integrations, and operating constraints. Explain why each candidate fits this project rather than starting with a predefined application structure.

Only shortlist specific frameworks after determining which shape fits. Language constraints may narrow the options. Select persistence, authentication, package managers, testing tools, and hosting where applicable, including whether each capability is needed at all.

### Comparison criteria

| Criterion | Evidence to consider |
| --- | --- |
| Product fit | Does it support the actual workflows without unnecessary infrastructure? |
| Developer fit | Can the responsible team review, debug, and maintain it confidently? |
| Local feedback | How easily can the application, database, and checks run locally? |
| Verification | Can we test business behavior, permissions, and browser journeys effectively? |
| Integration | How will client/server contracts, authentication, and errors stay consistent? |
| Deployment | What needs to be hosted, configured, migrated, monitored, and backed up? |
| Maintenance | Are dependencies supported, documentation current, and upgrade paths reasonable? |
| Cost | What are the expected costs for the first release and plausible growth? |

### Complete when

- The initial stack and deployment shape are agreed.
- Their relationship to the requirements is documented.
- Significant unresolved risks have an investigation plan.
- There is enough information to scaffold without inventing the architecture.

### Selection prompt

> Using the agreed brief and constraints, compare two or three suitable technical approaches. Explain their development, verification, deployment, maintenance, and cost tradeoffs. Check primary documentation for decision-critical claims. Recommend one approach and identify any uncertainty that needs a small experiment. Record the selected approach and its rationale once the decision is made.

## 7. Scaffold, verify, then create AGENTS.md

### Scaffold the smallest runnable application

Create the directories that the chosen architecture actually needs. Establish dependency management, local configuration examples, database setup if required, and a basic automated checking path. Use the selected tools' supported scaffolding and current documentation.

At this stage, establish that the application can start and that the intended persistence and deployment approach are feasible. Keep product behavior for the feature delivery cycle, where its specification and acceptance criteria can guide implementation.

### Verify before documenting commands

- Install dependencies successfully.
- Start the application using the intended local workflow.
- Run the available build, formatting, linting, type, and test checks as applicable.
- Confirm database connectivity and the migration workflow if a database is present.
- Record missing checks honestly; a script that runs no tests is not evidence of tested behavior.

### Draft AGENTS.md from reality

The agent should inspect the scaffold and the agreed decisions, then draft a short root `AGENTS.md` for your review. You do not need to author it manually.

| Include | Why |
| --- | --- |
| Brief project purpose and important scope boundaries | Keeps work aligned with the product |
| Non-obvious architectural responsibilities | Prevents recurring mistakes about where behavior belongs |
| Verified entry-point commands or pointers to their authoritative documentation | Helps the agent run and check work reliably |
| Repository-specific working and verification expectations | Defines useful completion behavior |
| Conditional pointers to the glossary, ADRs, and other relevant documents | Supplies detail when the task needs it |

Keep specifications, detailed setup documentation, and reusable skill procedures in their own sources. Reference them when needed rather than duplicating them in `AGENTS.md`. Add nested instruction files only when a subtree develops distinct guidance that earns a separate file.

### Complete when

The application runs, its documented commands have been exercised, and `AGENTS.md` accurately describes the repository. There is no need to predict every future convention.

### Drafting prompt

> Inspect this repository and our confirmed project decisions. Draft a minimal root AGENTS.md containing durable, project-specific guidance and pointers to the relevant documentation. Verify commands before documenting them. Keep unresolved questions separate, and do not duplicate the skills or feature specifications.

## 8. Define the release scope for the actual product

This step answers: **what must the first usable release do, and what can wait?** Perform it during discovery in section 5, before selecting technology in section 6. Its placement here provides detailed instructions; it is not an extra planning phase to postpone until after scaffolding.

The user supplies priorities and constraints. The agent proposes a scope from the discovery discussion, explains the tradeoffs, and revises it with the user. The user does not need to complete a specification alone.

### Inputs

- The initial project idea from Step 0.
- The current discovery conversation or product brief.
- Known users, mandatory requirements, budget, deadlines, and operating constraints.

Use the information already available. Ask targeted questions when a missing answer would materially change the release; leave other unknowns explicit.

### Work through these six steps

1. **Choose the primary user and outcome.** Write: "For [user or consumer], the first release enables [outcome], so that [benefit]." If several unrelated outcomes compete, ask the user which to deliver first.
2. **Describe one complete journey.** Write the starting condition, the user's actions, and the observable result. Include the necessary steps that make the result useful, not just an isolated screen, endpoint, or internal function.
3. **Propose the capabilities needed for that journey.** For each capability, explain what fails without it. Include necessary business rules, access controls, data handling, failure behavior, and operating requirements. Add accounts, roles, persistence, or integrations only when a confirmed need justifies them.
4. **Separate the scope decisions.** Classify each capability using the table below. Recommend a small coherent release and explain any tradeoff between scope, deadline, and available resources. Avoid presenting unsupported effort estimates as facts.
5. **Define observable release completion.** State how the user will know the journey works and which failure cases and operating conditions must be verified. These criteria guide later feature specs; they do not replace detailed test design.
6. **Review and record the decision.** Ask the user to correct missing essentials and remove unnecessary capabilities. Update the existing product brief with the agreed release scope and open questions. Create a brief in the configured documentation location only if none exists; keep one authoritative scope rather than duplicate copies.

### Classify proposed capabilities

| Classification | Decision rule | What to record |
| --- | --- | --- |
| Required for this release | Removing it breaks the selected outcome or violates a confirmed business, access, data, or operating requirement | The capability, its reason, and how completion will be observed |
| Later | It adds value, but the selected outcome still works without it | The capability and why it can wait |
| Excluded | It is outside the intended product or is deliberately unsupported | The boundary and its reason |
| Unresolved | Missing information prevents a sound decision | The question, its impact, and whether it blocks selecting technology or starting implementation |

A smaller release must still satisfy its applicable access, data integrity, and operating requirements. Resolve a critical dependency by including it, simplifying the journey, or reducing the intended audience or operating scope explicitly.

### Release-scope section for the product brief

```text
Release goal: For [user], enable [outcome] so that [benefit].
Primary journey: [starting condition] -> [actions] -> [observable result].

Required for this release:
- [Capability] — needed because [reason]; complete when [observable behavior].

Required business, access, data, and operating rules:
- [Applicable rule or condition and its effect on the release].

Later:
- [Capability] — can wait because [reason].

Excluded:
- [Capability or use case] — excluded because [reason].

Release completion:
- [Critical journey succeeds under the agreed conditions].
- [Relevant failure and access cases behave as agreed].
- [Applicable deployment and recovery conditions are verified].

Constraints and tradeoffs:
- [Constraint, decision, and consequence].

Open questions:
- [Question] — blocks [decision or work], or can wait until [point].
```

### Prompt to use

```text
Use grill-with-docs to define the first release scope for my project, following
section 8 of this guide. Use the project idea and discovery discussion already
available at [conversation or brief reference].

Propose a primary user, one useful outcome, and a complete journey. Identify the
capabilities and business, access, data, failure, and operating rules needed to
support it. Classify capabilities as required for this release, later, excluded,
or unresolved, and explain the reasons.

Recommend the smallest coherent release. Ask targeted questions for decisions
that materially change the scope, and review the proposed scope with me.
Record the agreed scope in the existing product brief, using the template above.
Keep technology choices open where they are not already confirmed.
```

If discovery already settled the scope, ask the agent to synthesize it directly and raise only contradictions or material gaps. A second full interview is unnecessary.

### Complete when and what happens next

- The user and agent agree on the release's primary outcome and complete journey.
- Required capabilities, later work, and exclusions are distinguishable.
- Important business and operating rules and observable completion criteria are recorded.
- Unresolved questions have an explicit impact; blockers to the next decision are resolved or assigned a bounded investigation.

Next, use this scope to compare technologies in section 6. After scaffolding, use `to-spec` for a selected feature within the release, then `to-tickets` to divide that feature into implementable slices. Release scope defines the boundary of the release; specs define behavior in detail; tickets organize delivery.

## 9. Feature delivery: specifications and tickets

### Before implementation

Use `to-spec` to synthesize the discussion into a feature specification. Include user-visible behavior, implementation decisions, testing decisions, and explicit exclusions. Agree on the public interfaces through which behavior will be tested.

Use `to-tickets` to propose the implementation breakdown. Review acceptance criteria, granularity, and blocking dependencies before publishing the tickets.

Prefer narrow vertical slices: a ticket should make an observable behavior work across the layers it needs. Avoid a sequence that builds the entire database, then the entire API, then the entire UI before anything can be exercised.

Foundational scaffolding is a separate bounded activity. Necessary infrastructure dependencies can precede a feature, but should not become a reason to build speculative infrastructure.

### Suggested delivery milestones

| Milestone | Demonstrable outcome | Important verification |
| --- | --- | --- |
| 0. Runnable foundation | The selected stack runs locally with a repeatable setup and checking path | Start/build checks and database/migration smoke checks where applicable |
| 1. First useful journey | One target user completes the smallest valuable action through the real application | Success, relevant failure cases, persistence and access rules where applicable |
| 2. Essential release behavior | The remaining capabilities required for the bounded release work | Business rules, error handling, integrations, and regression behavior |
| 3. Release hardening | The agreed operational and quality requirements are met | Deployment feasibility, observability, performance and recovery where relevant |
| 4. Release | The application runs in its intended environment and can be maintained | Deployment smoke journey, migrations where applicable, configuration, logs, and recovery checks |

Each milestone may contain several tickets. Size tickets after inspecting the selected stack and existing code; do not promise that a complex milestone fits in one agent session.

### Acceptance criteria template

- Given [precondition], [actor] can perform [action] and observe [result].
- When [invalid input or unavailable dependency], the application produces [defined response] and preserves [required state].
- When access restrictions apply, [disallowed actor] cannot perform [restricted action] or obtain [restricted data].
- Required data remains consistent across [refresh, retry, concurrent action, or other relevant condition].
- Applicable loading, empty, validation, and failure states have defined behavior.
- Each criterion has an appropriate verification method, with relevant automated checks and user-facing observations recorded.

### Specification and ticket prompts

> Use to-spec to synthesize the agreed feature [feature] from this conversation and the existing project documentation. Capture the user-visible behavior, implementation and testing decisions, and out-of-scope items. Surface contradictions before treating them as decisions.

> Use to-tickets on [spec reference]. Propose independently verifiable vertical slices, acceptance criteria, and genuine blocking dependencies. Size the work against the existing repository, and review the breakdown with me before publishing it.

## 10. Implementation and verification loop

For each ticket:

1. Read its full acceptance criteria, parent spec, relevant glossary entries, and applicable ADRs.
2. Inspect the existing implementation and tests before choosing an approach.
3. Establish the review baseline before editing, and retain the originating spec reference for review.
4. Use `implement`; it calls `tdd` where possible at the agreed testing interfaces and invokes `code-review` after implementation. A separate duplicate review invocation is usually unnecessary.
5. Work in small steps with focused checks during development and the appropriate broader suite at completion.
6. Exercise the user-visible path. Inspect errors and logs where behavior does not match expectations.
7. Address material review findings and rerun the checks affected by the fixes.
8. Report what changed, the verification evidence, and any remaining uncertainty.

Review has two distinct questions: does the change meet the originating spec, and does it meet the repository's coding standards? Passing automated checks does not answer either question completely.

### Evidence required to call a feature complete

- The acceptance criteria can be traced to automated checks or explicit manual observations.
- Relevant checks pass; failures and skipped checks are disclosed.
- The application works through its actual user interface where the feature has one.
- Permission and data-isolation behavior is verified where applicable.
- Database migrations and configuration changes are accounted for.
- Material review findings are resolved or explicitly dispositioned.
- The diff contains no unexplained scope expansion.

You remain responsible for judging the result. Ask the agent to explain a change or demonstrate behavior when the evidence is insufficient.

## 11. Retrospectives and architecture improvement

Run `retro` after substantive features, difficult investigations, or sessions with repeated friction. Examine where time went, which corrections repeated, and which mistakes better tools or checks could catch. A short routine change does not require a formal retrospective every time.

Prefer fixing the cause: wire an existing check into the normal workflow, improve an error message, add a useful navigation pointer, or clarify an ambiguous decision. Add instructions when guidance is the appropriate remedy. Remove instructions that are stale or redundant.

Run `improve-codebase-architecture` when repeated work exposes structural friction or a planned feature is difficult because of the current design. Useful triggers include scattered permission checks, frequent changes across many unrelated files, excessive mocking, and recurring difficulty locating behavior.

That skill surveys the codebase, presents candidates, and includes a design discussion after you choose one. Evaluate the benefit against upcoming work and the cost of change. An accepted change can proceed through `to-spec -> to-tickets -> implement -> retro`.

## 12. Deploying a real first release

Account for deployment during technology selection, then refine the release procedure using the actual application. Complete these items before calling the first release operational:

- Choose the hosting arrangement for the application and any supporting services, and document required configuration.
- Establish a repeatable build and deployment procedure, including migration ordering where relevant.
- Run the relevant checks automatically for changes.
- Provide useful request/error logs and a basic health signal.
- Exercise the critical user journey in the deployed environment.
- Verify authentication, authorization, and data isolation where the product requires them.
- Establish recovery for persisted data where applicable, and demonstrate a restore or an equivalent supported procedure.
- Record how to recover a failed application deployment and, where relevant, handle a migration that cannot simply be reversed.
- Document enough setup and operation information for another developer to reproduce the workflow.

Choose the simplest mechanisms that meet the agreed release requirements. This guide does not presume a cloud vendor, container platform, or deployment architecture. After release, track material errors and user feedback, and route follow-up work through the appropriate feature or bug-fix cycle.

## 13. Adapt the workflow during delivery

Evaluate the process using delivery evidence. Useful signals include:

- Time from an agreed request to verified behavior.
- Rework caused by missed requirements, ambiguous decisions, or implementation defects.
- Defects found before and after release.
- Repeated agent mistakes and whether environment changes prevent recurrence.
- Operational effort and reliability after deployment.

Use existing tickets, checks, and retrospectives to capture meaningful evidence rather than creating a reporting task for every small change. Adjust the process when its cost or gaps become clear.

| Situation | Recommended path |
| --- | --- |
| New product with an unknown stack | Follow preparation, discovery, technology selection, scaffolding, and feature delivery |
| New feature with unresolved behavior | Use grill-with-docs, then the full feature cycle |
| Clear feature with an existing agreed spec | Start with ticket breakdown or implementation, depending on size |
| Small, well-understood correction | Inspect, implement, run relevant checks, and review the diff |
| Uncertain bug or performance regression | Use diagnosing-bugs to establish a reproducer and investigate before fixing |
| Repeated structural friction | Use improve-codebase-architecture and specify the chosen change |
| Recurring agent or tooling problems | Use retro and improve the environment |

## 14. Responsibilities

| You | AI agent |
| --- | --- |
| Explain the problem, priorities, and constraints | Ask focused questions and expose assumptions |
| Decide product behavior and significant tradeoffs | Investigate options and recommend approaches with evidence |
| Review specs, ticket breakdowns, and important design choices | Draft and maintain those artifacts |
| Judge the implementation and exercise critical behavior | Implement, run checks, investigate failures, and report evidence |
| Retain understanding and ownership of the application | Improve tooling and documentation from observed friction |

## 15. Starting checklist for every new project

- [ ] Before invoking skills, verify that Matt Pocock's collection is installed and available; install and activate it if needed.
- [ ] Identify the product owner or decision maker.
- [ ] Create or select the project folder and inspect any existing repository guidance.
- [ ] Run repository-specific skill setup and configure ticket/documentation destinations.
- [ ] Begin the main workflow after completing these prerequisites.
- [ ] Capture a rough project idea using Step 0 and save it in `docs/project-brief.md`.
- [ ] Separate mandatory constraints, preferences, and unknowns.
- [ ] Run discovery and define the smallest useful release.
- [ ] Compare viable technical approaches and record the chosen direction.
- [ ] Investigate material unknowns before building on their assumptions.
- [ ] Scaffold and verify the smallest runnable project.
- [ ] Draft and review a minimal, accurate AGENTS.md.
- [ ] Specify the first useful feature and agree on its verification boundaries.
- [ ] Break it into reviewable tickets with acceptance criteria and dependencies.
- [ ] Implement, verify, review, and resolve findings.
- [ ] Improve the environment when the work exposes recurring friction.
- [ ] Complete the applicable deployment and recovery checks before release.

The initial inputs can be incomplete. Discovery resolves them before guesses become implementation commitments.

### One prompt to start a future project

```text
Use the AI-first development guide at [guide path] to start my project.

My project idea: [describe the project you want to create]
Additional context: [optional users, requirements, constraints, preferences,
existing code, or uncertainties; write unknown where undecided]

Prerequisite A: verify that Matt Pocock's skills are installed and available to
the selected agent. Reuse an available installation or complete installation
and activation first. If installation needs a project folder, create or select
an empty root; framework scaffolding can wait.

Prerequisite B: prepare the target project folder, inspect applicable instructions,
initialize Git if needed, and run setup-matt-pocock-skills. Configure the task
and documentation locations before beginning the main workflow below.

0. Capture the initial project input from my idea and context. Summarize the
   intended project, separating facts, preferences, and unknowns. Ask only enough
   to identify the project; use discovery for the remaining questions.
1. Use grill-with-docs to clarify this project's purpose, users or consumers,
   requirements, and smallest useful outcome. Follow section 8 to agree on the
   first release scope. Ask about missing information.
2. Derive the project scope and technical options from my inputs. Keep choices
   open until the requirements and constraints support a recommendation.
3. Once the technical direction is agreed, scaffold the smallest runnable
   project, verify its commands, and draft a minimal AGENTS.md from the actual
   repository and confirmed decisions.
4. Continue through to-spec, to-tickets, and implement for the first feature.
   Report verification evidence and unresolved questions.
5. Use retro when the work exposes improvements to the development environment.

Use my project throughout. Include capabilities and infrastructure only when
supported by its confirmed requirements.
```

## 16. Sources for the workflow

- [Matt Pocock's skills repository and setup instructions](https://github.com/mattpocock/skills)
- [grill-with-docs](https://github.com/mattpocock/skills/blob/main/skills/engineering/grill-with-docs/SKILL.md)
- [to-spec](https://github.com/mattpocock/skills/blob/main/skills/engineering/to-spec/SKILL.md)
- [to-tickets](https://github.com/mattpocock/skills/blob/main/skills/engineering/to-tickets/SKILL.md)
- [implement](https://github.com/mattpocock/skills/blob/main/skills/engineering/implement/SKILL.md)
- [code-review](https://github.com/mattpocock/skills/blob/main/skills/engineering/code-review/SKILL.md)
- [retro](https://github.com/mattpocock/skills/blob/main/skills/engineering/retro/SKILL.md)
- [improve-codebase-architecture](https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md)
- [Writing for agents](https://github.com/mattpocock/skills/blob/main/skills/productivity/writing-for-agents/SKILL.md)
- [OpenAI guidance on AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)

Skill behavior can change. Recheck the installed definitions when setting up the actual project, particularly their configuration requirements and commit/review behavior.

