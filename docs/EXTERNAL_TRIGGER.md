# External trigger (backup so GitHub's cron delays can never cost you a session)

GitHub's own `schedule` trigger can be 1-22 hours late or dropped. The workflows therefore
have **two early cron triggers per session** *and* accept `workflow_dispatch`, which an
external scheduler can call at an exact time. Slots are idempotent (`data/slots_done.json`),
so extra triggers are harmless: they see the slots are done and exit in seconds.

## Session map (IST, Mon-Fri)

| Workflow file | Slots | GitHub cron (IST) | Suggested external trigger | Cutoff |
|---|---|---|---|---|
| `morning_session.yml` | 09:00 09:08 09:15 09:30 11:00 | 07:35, 08:25 | **08:20** | 11:15 |
| `afternoon_session.yml` | 15:35 18:00 | 13:35, 14:35 | **14:20** | 18:15 |
| `night_session.yml` | 21:00 | 18:35, 19:35 | **19:50** | 21:15 |

## Setup with cron-job.org (free) - about 10 minutes

1. **Create a fine-grained personal access token** (GitHub -> Settings -> Developer settings ->
   Fine-grained tokens). Repository access: *only* `indian-market-tracker`. Permission:
   **Actions: Read and write** (nothing else). Set an expiry (max 1 year) and put the date in your
   calendar - an expired token fails silently.
2. At cron-job.org create three jobs (time zone **Asia/Kolkata**, Monday-Friday), one per row above:
   * URL: `https://api.github.com/repos/SudhirRaut-QA/indian-market-tracker/actions/workflows/morning_session.yml/dispatches`
     (use `afternoon_session.yml` / `night_session.yml` for the others)
   * Method: `POST`
   * Headers:
     * `Authorization: Bearer <YOUR_TOKEN>`
     * `Accept: application/vnd.github+json`
     * `X-GitHub-Api-Version: 2022-11-28`
     * `User-Agent: market-tracker-trigger`
   * Body: `{"ref":"main"}`
   * Success = HTTP **204**. Turn on cron-job.org's failure notification e-mail.
3. Test once with "Run now", then check the Actions tab for a new `workflow_dispatch` run.

Use a **personal** account/e-mail for the scheduler and token, not a corporate one.

## Safety notes
* Never commit the token. It only lives in the external service.
* Token scope is limited to this repo's Actions; it cannot read code or secrets.
* If you rotate the token, update all three cron-job.org jobs.
* Manual run any time: Actions -> pick the session -> *Run workflow*.
