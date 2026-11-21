---
name: github-repo
description: Initialize git, create a GitHub repository with gh CLI and push the project. Use when a project must be uploaded to GitHub ("sube a github", "crea el repo"), or as the first step of deploy-github-pages, deploy-render or deploy-vercel.
---

# Push a project to GitHub

Environment: PowerShell 7 or Windows PowerShell 5.1: write commands that run on both (no && or ||; use ; and if ($?) { }).

## 1. Prerequisites
1. Check gh: `Get-Command gh -ErrorAction SilentlyContinue`
   - Missing: ask the user to run `! winget install --id GitHub.cli -e` and restart the terminal.
2. Check the session: `gh auth status`
   - Not logged in: ask the user to run `! gh auth login` (interactive; don't launch it yourself).
3. Check the git identity: `git config user.name` and `git config user.email`. If missing, ask the user.

## 2. Confirm with the user BEFORE creating
- Repo name (default: folder name, lowercase with hyphens).
- Visibility: public or private. Note: GitHub Pages on private repos requires a paid plan.

## 3. Security before the first commit
- Create or update .gitignore with at least: node_modules/, dist/, build/, .env, .env.*, .vercel/, *.log, .DS_Store, Thumbs.db
- Scan for secrets: Grep for `(api[_-]?key|secret|token|password)\s*[:=]` and for .env files. If anything shows up, stop and warn the user.

## 4. Create and push
If the folder is not a git repo:
```powershell
git init -b main
git add .
git commit -m "Initial commit"
gh repo create <name> --<public|private> --source . --remote origin --push
```
If it is already a repo with a remote:
```powershell
git add .
git commit -m "<message>"
git push
```

## 5. Output
Return:
- Repo URL: `gh repo view --json url -q .url`
- Owner: `gh repo view --json owner -q .owner.login`
- Branch: main
