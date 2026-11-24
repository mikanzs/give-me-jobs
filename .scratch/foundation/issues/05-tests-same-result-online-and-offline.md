# 05: Tests give the same result online and offline

**What to build:** The test suite never reaches the internet. The "is this job still open?" check is off in the test
workspace by default and gets its own tests against a fake HTTP responder. The pipeline test that failed online then
passes everywhere. See spec: Foundation (Hermetic tests).

**Blocked by:** 03 (Git repository with commit guard)

**Status:** ready-for-agent

- [ ] The full-pipeline apply test passes with network access available
- [ ] The open-posting check is tested with a fake responder for: 404, 200 with "closed" wording, plain 200, and unreachable
- [ ] No test performs a real network request
