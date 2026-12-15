# 07 Hands-On: Setting Up a "Daily Brief" Automation Yourself

Reading without practicing is the same as not learning at all. Below, we'll walk you through setting up a minimal scheduled automation inside the desktop app and verifying that it runs. We're choosing the **Automations** path here because it doesn't require admin privileges or checking out a repository--making it the lowest-barrier, fastest way for beginners to see results.

> **Prerequisites:** You have installed the Codex desktop app, are logged in and ready to go, and have a local project open (ideally a Git repository so you can experience `worktree`). The UI buttons mentioned in this section may vary by version, so go by what is actually displayed locally; commands, fields, and default behaviors follow the official documentation.

---

## Step 1: Manually test your prompt in a regular chat first (strongly recommended by the official docs)

Open your project, start a regular chat, and manually drop in the task you want to automate to give it a test run. For example:

```text
Look at the commits in this repository over the last 24 hours and write a short brief in Chinese:
- Group changes by topic (do not list commits one by one)
- Explain what changed in one or two sentences per group
- If there were no commits in the past 24 hours, simply say "No new commits in the past 24 hours"
```

**Expected outcome:** Codex reads the Git history and generates a grouped brief (or clearly tells you there were no commits during that period). This step confirms whether your prompt is clear and whether the output is usable. If it feels too wordy or goes off track, tweak the prompt on the spot and try again until it feels right--modifying the prompt is cheapest at this stage.

---

## Step 2: Have Codex set it up as a scheduled automation

Once your manual prompt test runs smoothly, the easiest way forward is to ask Codex to create it directly (officially recommended). In the same chat, say:

```text
Set up the brief task we just ran as a standalone automation that runs every day at 9:00 AM,
running on a worktree without touching my local files. If there are no new commits, archive it automatically and don't bother me.
```

**Expected outcome:** Codex will help draft the automation's prompt, select the right type (standalone automation), set the schedule to 9:00 AM daily, and confirm that it runs on a `worktree`. It may ask you to confirm a few details (frequency, scope)--just click confirm. You can also manually create a new one in the **Automations** panel in the app's sidebar with the exact same result.

Want a different cadence? Custom cron syntax is officially supported--such as "every Monday at 9:00 AM." When you need an exact schedule, select custom schedule during creation and enter a cron expression.

---

## Step 3: Confirm it is listed in the Automations panel

Go check the **Automations** panel in the Codex app sidebar.

**Expected outcome:** The automation you just set up appears in the list, displaying its schedule (daily at 9:00 AM), type (standalone), and where it runs (`worktree`). Seeing it in the list means it's officially on duty.

---

## Step 4: Trigger a run manually--don't wait until tomorrow morning

You don't need to wait until 9:00 AM tomorrow to verify it works. Find the automation in the panel and manually trigger a run (the official docs advise reviewing the first few outputs after scheduling, and a manual run is the fastest way to review).

**Expected outcome:**
- It starts running in the background (you can see the run's status in the panel).
- Once finished, if there are commits, the run appears in **Triage** (inbox) with the brief attached; if there were no commits in the past 24 hours, it archives automatically per your prompt without entering Triage.
- Seeing that brief in Triage (or seeing it properly archived) means the entire pipeline works end-to-end.

---

## Step 5: Review the output, then decide whether to keep it

Open the brief in Triage and read through it: Are the groupings right? Is anything missing? Does the wording flow naturally? If anything feels off, go back and adjust the automation's prompt (the official docs recommend reviewing the first few outputs and adjusting the prompt or frequency as needed). If you decide you no longer need the task, archive it--especially since it runs on a `worktree`, as the official docs remind you to archive unused runs promptly so old worktrees don't pile up and take up disk space.

Once you've completed these five steps, you've walked through the entire workflow firsthand: **test prompt manually -> have Codex schedule the automation -> confirm in the panel -> trigger manually to verify -> review and decide whether to keep**. Setting up any background task in the future follows this exact same process--you're just swapping out the prompt and schedule.

---

> **One-Sentence Summary:** Getting started takes just five steps--test your prompt in a regular chat, have Codex set it up as a daily 9:00 AM standalone automation (on a `worktree`), confirm it in the panel, trigger a manual run instead of waiting, and review before deciding to keep it; running through this pipeline once beats memorizing ten configuration rules.
