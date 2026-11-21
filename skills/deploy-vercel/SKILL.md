---
name: deploy-vercel
description: Deploy a website or app to Vercel using the CLI through npx (preview and production), optionally connected to GitHub for automatic deploys. Use when the user asks to deploy on Vercel ("despliega en vercel").
---

# Deploy to Vercel

Environment: PowerShell 7 or Windows PowerShell 5.1. Use `npx vercel@latest` (no global install needed).

## 1. Login (once; the user does this)
Check the session: `npx vercel@latest whoami`
If not logged in, ask the user to run: `! npx vercel@latest login`

## 2. Configuration
- Frameworks (Vite, Next, Angular, Astro...): auto-detected, no config needed.
- Plain static HTML: no config needed.
- SPA with client-side routes: create `vercel.json`
```json
{
  "rewrites": [{ "source": "/(.*)", "destination": "/index.html" }]
}
```
- If the user already has a vercel.json: respect it.

## 3. Deploy
Preview first:
```powershell
npx vercel@latest --yes
```
Confirm with the user, then production:
```powershell
npx vercel@latest --prod --yes
```
`--yes` accepts the defaults when linking the project. It creates `.vercel/`, which must be in .gitignore.

## 4. Automatic deploys from GitHub (optional)
If the repo exists (skill `github-repo`):
```powershell
npx vercel@latest git connect
```
After that, every push to main goes to production and every PR gets a preview.

## 5. Environment variables
```powershell
npx vercel@latest env add NAME production
```
Never write secrets in vercel.json or in the code.

## Known pitfalls (learned 2026-09-26)
- **`BLOCKED` / `COMMIT_AUTHOR_REQUIRED` on Hobby:** Vercel must match the HEAD commit author to a Git account. Use the GitHub noreply email for the repo: `git config user.email "<id>+<login>@users.noreply.github.com"` (id from `https://api.github.com/users/<login>`), commit, redeploy. Check the reason with `MSYS_NO_PATHCONV=1 npx vercel@latest api /v13/deployments/<url>` (`readyStateReason`, `seatBlock`).
- **Git Bash mangles API paths** (`/v13/...` becomes a Windows path): prefix `MSYS_NO_PATHCONV=1`.
- **`<project>.vercel.app` may belong to someone else.** Check with curl that the page title is ours. Generated URLs (`*-<team>.vercel.app`) are behind Deployment Protection (302). For a public URL, add a free subdomain as a project domain (not `vercel alias set`, which stays protected): `MSYS_NO_PATHCONV=1 npx vercel@latest api /v10/projects/<project>/domains -X POST -f name=<free-name>.vercel.app`.
- The CLI creates `.env.local` with an OIDC token: make sure `.env*` and `.vercel` are gitignored.

## Verification
The CLI prints the URL. Check it with:
`(Invoke-WebRequest <url> -UseBasicParsing).StatusCode`
Hand the user the production URL (`<project>.vercel.app`).
