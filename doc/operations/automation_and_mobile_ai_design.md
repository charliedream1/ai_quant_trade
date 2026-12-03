# Automation and Mobile AI

## Navigation

The Automation & Notifications workspace owns Scheduled Jobs and Mobile Notifications. Scheduled Jobs displays the next scheduled time and latest execution result. Select a task to see its history and follow the link to its result page. The notification bell opens the selected job history or mobile settings. Existing Administration job URLs resolve to the new workspace.

Mobile Notifications shows connection and binding status, subscription controls and test delivery. Gateway controls are available under Advanced Settings. AI Workbench includes a shortcut to this page and uses the same job drafting component as Scheduled Jobs.

## AI scheduling

Use the selected enabled model API to draft one job from a natural-language request. Render the saved draft with its task type, recurrence, Shanghai time zone, UTC Cron and first expected run. Resolve the Cron centrally and use explicit weekday names so early-morning Shanghai schedules map to the same weekdays under APScheduler and the fallback scheduler.

The draft accepts only the configured public news, market refresh and system health jobs. Use typed fields for daily, weekday, weekly or approved interval schedules. Ambiguous requests return a clarification. The model receives the scheduling option list and the user's request. A validated draft has a limited lifetime and requires a deliberate save action. Saving creates an inactive job and records its ID atomically. Submit the same draft twice and the first job ID is returned.

## Mobile permissions

An approved chat with the ask grant can use the AI conversation command. Its history belongs to that binding. The separate plan job grant allows submitting a schedule proposal for review. The mobile gateway delivers a draft ID to the requesting chat. A user with access to the web workspace opens the draft, verifies its fields and saves it. Recheck binding approval and revision at review and save. The scheduler rejects deletion and provides the disable action. Existing remote enable or disable requests apply only to granted templates and require an exact action confirmation.

Verify navigation, the task preview and one-time persistence in a browser. Verify duplicate submissions, model output constraints, mobile grant checks, binding revocation, rejection of deletion, and Shanghai weekday behavior in isolated tests.
