Tailor my application for job $ARGUMENTS.

1. `gmj show $ARGUMENTS` and `gmj cv check $ARGUMENTS`.
2. If the decision is "Light optimisation" or "Custom CV", run `gmj cv tailor $ARGUMENTS`.
3. If no LLM is configured and the decision is "Custom CV", write an improved summary and reworded bullets yourself,
   using ONLY `profile/master_profile.yaml` (same numbers, same titles, no new tools), then regenerate the DOCX with
   `give_me_jobs.cv.render.render_cv` and run `gmj cv check $ARGUMENTS --cv <new file>` to verify parsing.
4. Show me: decision, the ATS match before → after tailoring (`gmj show $ARGUMENTS`), what changed, honest gaps
   (not added), and the file path.
