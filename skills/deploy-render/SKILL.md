---
name: deploy-render
description: Deploy a site or service to Render using a render.yaml Blueprint (reuses the user's existing one, or generates one). Use when the user asks to deploy on Render ("despliega en render").
---

# Deploy to Render (Blueprint)

Environment: PowerShell 7 or Windows PowerShell 5.1. Render deploys from a Git repo, so the project must be on GitHub first (skill `github-repo`).

## 1. render.yaml
- If `render.yaml` already exists at the root, or the user provides one: USE IT AS-IS. Only validate the YAML syntax and flag suspicious fields; never rewrite it without permission.
- Otherwise, generate one for the project type.

### Static site without a build
```yaml
services:
  - type: web
    name: <name>
    runtime: static
    buildCommand: echo "no build"
    staticPublishPath: .
    headers:
      - path: /*
        name: X-Content-Type-Options
        value: nosniff
```

### Static site with a build
```yaml
services:
  - type: web
    name: <name>
    runtime: static
    buildCommand: npm ci && npm run build
    staticPublishPath: ./dist
    pullRequestPreviewsEnabled: false
    routes:            # only for SPAs with client-side routes
      - type: rewrite
        source: /*
        destination: /index.html
```

### Node service (backend)
```yaml
services:
  - type: web
    name: <name>
    runtime: node
    plan: free
    buildCommand: npm ci
    startCommand: npm start
    envVars:
      - key: NODE_ENV
        value: production
      - key: API_KEY
        sync: false     # value is entered in the dashboard, never in the yaml
```
Note: `&&` inside buildCommand is fine (Render runs it on Linux, not PowerShell).

## 2. Security
Never put secrets in render.yaml. Use `sync: false` or an Environment Group.

## 3. Push
Commit and push render.yaml.

## 4. Create the Blueprint (first time only; the user does this)
Give the user this link, which opens the Blueprint in Render:
`https://render.com/deploy?repo=<repo URL>`
Or: Dashboard -> New -> Blueprint -> connect the repo -> Apply.
For private repos, Render needs GitHub access (Render's GitHub App).

## 5. Later deploys
Automatic on every push to main. Changes to render.yaml sync automatically.

## Verification
Ask the user for the `*.onrender.com` URL (or read it from the dashboard) and check:
`(Invoke-WebRequest <url> -UseBasicParsing).StatusCode`
Free plan: web services can take ~50 s on the first hit after idling (cold start). Static sites don't.
