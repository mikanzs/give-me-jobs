Run today's job-search cycle and brief me.

1. `gmj run-daily` (respects `apply.mode`: config/settings.local.yaml over config/settings.yaml).
2. Read the newest file in `data/reports/` and `gmj jobs --stage review`.
3. For each job in the review queue, open `gmj show <id>` and tell me in one line whether Brazil hiring is verified,
   quoting the posting. Do not change any eligibility yourself.
4. List `gmj pending` questions grouped by type (sensitive vs. ordinary) so I can answer them in one go.
Keep the briefing under 25 lines.
