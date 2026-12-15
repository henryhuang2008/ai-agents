# Codex Daily Engineering Digest Setup Guide

This guide walks through setting up an automated daily engineering digest using **OpenAI Codex** connected to **GitHub**, **Jira (Atlassian)**, **Slack**, and **Microsoft Outlook Email**, delivered directly to you via Slack DM.

---

## Step 1: Install & Connect All Four Plugins

You can install these plugins either through the **Codex Desktop / Web UI** or via the **Codex CLI**:

### Option A: Via Codex App (Desktop or Web)
1. Open **Settings → Plugins** (or type `/plugins` in the composer).
2. Search for and install:
   - **GitHub** (`github`)
   - **Slack** (`slack`)
   - **Atlassian / Jira** (`atlassian`)
   - **Outlook Email** (`outlook-email`)
3. Click **Connect / Authenticate** on each plugin and sign in with your work accounts.
   > **Note:** Some corporate Microsoft 365 tenants require IT admin consent the first time you connect Outlook.

### Option B: Via Codex CLI
1. Run `codex plugin list` to verify the available plugin names (`github`, `slack`, `atlassian`, `outlook-email`).
2. Install and authenticate each plugin via `codex plugin install <plugin-name>` (or configure MCP endpoints in `~/.codex/config.toml`).
3. Type `/mcp` inside a Codex session to confirm all four tools show as active and authenticated.

---

## Step 2: Run a Manual Test & Grant Auto-Approval

Before scheduling the recurring task, run the prompt once manually so you can approve tool permissions:

1. Open a new Codex thread and paste the automation prompt from **Step 4**.
2. When Codex asks for permission to read GitHub, Jira, Slack, Outlook, and **send a Slack DM**, approve each prompt and choose **Always allow** (or configure `require_approval = "never"` for those specific read/DM tools in your Codex settings) so background runs do not pause waiting for manual confirmation.
3. Verify the formatting in your Slack Direct Messages.

---

## Step 3: Schedule the Daily Automation

1. In Codex, open **Scheduled** (or **Automations**) in the left sidebar and click **New task**.
2. Paste your customized prompt from **Step 4** into the instructions field.
3. Set the recurrence to **Daily** at your preferred morning time (for example, `8:30 AM` on weekdays).
4. **Hosting Note:**
   - If created on **ChatGPT / Codex Web**, the task runs in the cloud automatically.
   - If created inside the **Codex Desktop App**, your computer must be awake and running Codex at the scheduled time.

---

## Step 4: Copy-Pasteable Codex Automation Prompt

Replace the bracketed placeholders (`[your-org/repo-1]`, `[PROJECT_KEY]`, `[#engineering]`, and `[Your Slack User ID]`) with your actual values before saving.

> **Tip — Finding your Slack User ID:** Click your profile picture in Slack → **Profile** → click the three dots (`⋮`) → **Copy member ID** (it looks like `U0123ABCD`). Using your Member ID guarantees Codex DMs you reliably.

```text
Generate my Daily Engineering Digest for the last 24 hours by gathering data from GitHub, Jira, Slack, and Outlook Email, then send the final report to me as a Slack Direct Message.

### 1. Data to Gather
- **GitHub ([your-org/repo-1], [your-org/repo-2]):**
  - Open PRs where my review is requested (include author and CI check status).
  - My open PRs that are approved and ready to merge, or have failing CI checks.
  - PRs merged in the last 24 hours.
- **Jira (Project: [PROJECT_KEY]):**
  - Active sprint issues assigned to me (group by Blocked, In Progress, and Done in the last 24 hours).
  - Highlight any overdue or high-priority blockers.
- **Slack ([#engineering], [#alerts]):**
  - Direct @mentions of me that I haven't replied to yet.
  - Major decisions, incident alerts, or deployment notices from the last 24 hours.
- **Outlook Email (Inbox):**
  - Unread or flagged emails from the last 24 hours that require a reply, contain action items, or come from key stakeholders/leadership (ignore automated newsletters and marketing emails).

### 2. Formatting Rules (Strict Slack mrkdwn)
Format the message specifically for Slack so it renders cleanly:
- Use single asterisks for *bold* (do NOT use double asterisks **).
- Format all links as `<URL|Display Text>` (do NOT use standard Markdown `[text](url)`).
- Keep bullet points concise (1 line per item) using `•`.
- If a section has no updates, write `_No updates in the last 24 hours._` instead of omitting the section.

### 3. Output Template
*Daily Engineering Digest — [Today's Date]*

*GitHub (PRs & Reviews)*
• *Needs Review:* <PR_URL|#123> PR Title by @author (CI: Passing/Failing)
• *Ready to Merge / Action Needed:* <PR_URL|#124> PR Title — Status
• *Merged Yesterday:* <PR_URL|#120> PR Title

*Jira (Current Sprint)*
• *Blocked:* <JIRA_URL|KEY-101> Issue Summary — Blocker reason
• *In Progress:* <JIRA_URL|KEY-102> Issue Summary (Due date if set)
• *Done:* <JIRA_URL|KEY-100> Issue Summary

*Slack Highlights*
• *@sender* in <#CHANNEL_ID>: "Brief summary of mention or thread" (<THREAD_URL|View thread>)

*Outlook Email (Action Needed)*
• *Sender Name:* "Email Subject" — 1-line summary of what they need from me

### 4. Delivery Action
Send this formatted digest via Slack DM to user ID `[Your Slack User ID]`. Do not post to any public channels or send any email replies.
```
