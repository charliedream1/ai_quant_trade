# Automation and Job History

Open **Automation & Notifications → Scheduled Jobs**. Select a job row to view its execution history and available result links. Review the schedule before enabling it.

Use the job history to check launches, duration and success or failure. Make a one-time run before relying on a recurring schedule. Pause a job to stop future launches and inspect active runs separately. [Messaging notifications](messaging_channels.md)

## News collection results

- Under **Automation & Notifications → Scheduled Jobs**, select the job or enter its ID and select **View history**. Successful runs show the active feed, articles fetched, and new articles saved.
- Read the collected articles and original links under **Market Research → Market Analysis → Market News**. Open the notification bell to see task status. Mobile delivery requires a bound chat subscribed to scheduled jobs. [Messaging setup](messaging_channels.md)
- News collection tries Eastmoney first and switches to Sina 7×24 if it fails. If both fail, the default policy retries once after 65 seconds. Failed retries retain stored articles and record the reason in job history. Use `retry_times` in the job parameters to override the retry count.

## Schedule a job with AI

Open the scheduling assistant here or in **AI Workbench → Automation**. Describe an approved task and its timing, such as collecting news at 09:00 on weekdays in Shanghai. Select an enabled model API or use the default. Check the draft's task type, recurrence, and first run. Save it as a disabled job, then enable it from the list when ready. Use **Disable** to stop future runs. To approve a mobile draft, enter its ID in the same panel. [Mobile interaction and permissions](messaging_channels.md)
