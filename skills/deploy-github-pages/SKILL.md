---
name: deploy-github-pages
description: Deploy a website to GitHub Pages (static straight from a branch, or with a build through GitHub Actions). Use when the user asks to publish on GitHub Pages ("despliega en github pages").
---

# Deploy to GitHub Pages

Environment: PowerShell 7 or Windows PowerShell 5.1. Requires an authenticated gh.

## 0. Repo
If the project is not on GitHub yet, run the `github-repo` skill first.

## Case A: static site without a build (index.html at the root)
```powershell
gh api repos/{owner}/{repo}/pages -X POST -f "source[branch]=main" -f "source[path]=/"
```
- gh resolves `{owner}` and `{repo}` from the current remote. Run this inside the project folder.
- If it returns 409 (already exists), update it with `-X PUT` instead of POST.

## Case B: site with a build (Vite, React, Angular, Astro...)
1. Set the base path to the repo name:
   - Vite: `base: '/<repo>/'` in vite.config
   - Angular: `ng build --base-href /<repo>/`
   - Astro: `site` + `base: '/<repo>'`
   - Next.js: `output: 'export'`, `basePath: '/<repo>'`, `images.unoptimized: true`
2. Create `.github/workflows/pages.yml`:
```yaml
name: Deploy to GitHub Pages
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: true
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 20
          cache: npm
      - run: npm ci
      - run: npm run build
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: ./dist   # build output folder (Angular: ./dist/<project>/browser)
  deploy:
    needs: build
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - id: deployment
        uses: actions/deploy-pages@v4
```
3. Enable Pages in workflow mode:
```powershell
gh api repos/{owner}/{repo}/pages -X POST -f build_type=workflow
```
4. Commit and push the workflow. Follow the run with `gh run watch`.

## SPA with client-side routes
GitHub Pages has no rewrites. Copy index.html to 404.html in the build output, or use hash routing.

## Verification
- `gh api repos/{owner}/{repo}/pages -q .html_url` to get the URL.
- Wait 1-2 minutes and confirm it returns 200:
  `(Invoke-WebRequest <url> -UseBasicParsing).StatusCode`
- If you get a 404: check that index.html exists at the published root and that paths are relative.

Hand the user: https://<owner>.github.io/<repo>/
