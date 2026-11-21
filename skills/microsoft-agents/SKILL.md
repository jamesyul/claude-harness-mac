---
name: microsoft-agents
description: Build Microsoft AI agents - Microsoft 365 Copilot declarative agents (manifest, instructions, knowledge, capabilities, API/MCP plugins, Microsoft 365 Agents Toolkit, TypeSpec), Agent Builder, Copilot Studio agents, custom engine agents (Microsoft 365 Agents SDK), Azure AI Foundry Agent Service and Microsoft Agent Framework. Use when designing, writing, debugging or evaluating any Microsoft agent, after agent-platform-selector chose a Microsoft option.
---

# Microsoft agents

Ground every technical claim in the official docs below (local library first, then the microsoft-learn MCP tools, then web). Manifests, schemas and licensing change often: always open the page for the version you use.

## Where the docs are (local, `~/SecondBrain\_docs\ai-agents\`)
| Topic | Path |
|---|---|
| Overview / choosing agent type | `m365copilot-docs/docs/agents-overview.md`, `planning-guide.md` |
| Licensing, costs, prerequisites | `m365copilot-docs/docs/cost-considerations.md`, `prerequisites.md` |
| Declarative agent: build, instructions, best practices | `m365copilot-docs/docs/build-declarative-agents.md`, `declarative-agent-instructions.md`, `declarative-agent-best-practices.md` |
| Declarative agent manifest (latest schema) | `m365copilot-docs/docs/declarative-agent-manifest-1.8.md` (older: 1.0–1.7) |
| Knowledge (SharePoint, connectors, web) | `build-declarative-agents-add-knowledge.md`, `knowledge-sources.md` |
| Capabilities (code interpreter, image generator…) | `build-declarative-agents-add-capabilities.md`, `declarative-agent-capabilities-ids.md` |
| Actions: API plugins / MCP plugins | `overview-plugins.md`, `build-api-plugins-*.md`, `build-mcp-plugins.md`, `plugin-manifest-2.4.md`, `plugin-authentication*.md` |
| TypeSpec authoring | `overview-typespec.md`, `build-declarative-agents-typespec.md` |
| Agent Builder (low-code in Copilot) | `agent-builder*.md`, `agent-templates-overview.md` |
| Copilot Studio link | `copilot-studio-experience.md`, `copy-agent-to-copilot-studio.md` (Copilot Studio's own docs are not local → microsoft-learn MCP) |
| Custom engine agents / Agents SDK | `overview-custom-engine-agent.md`, `custom-engine-agent-architecture.md`, `create-deploy-agents-sdk.md`, `m365-agents-sdk.md`; SDK repo docs: `microsoft-agents-sdk/` |
| Evaluation | `evaluation-overview.md`, `evaluations-cli-*.md` |
| Publish / manage | `publish.md`, `manage.md`, `declarative-agents-multi-environment.md` |
| Foundry Agent Service | `azure-ai-docs/articles/foundry/agents/` (`overview.md`, `quickstarts/`, `how-to/`) |
| Microsoft Agent Framework | `azure-ai-docs/agent-framework/` (`overview/`, `get-started/`, `agents/`, `workflows/`) |

## Workflow
1. **Confirm the choice** from `agent-platform-selector` and the prerequisites: licence type, Copilot Studio pay-as-you-go, custom app upload allowed, who publishes (user vs admin). Stop and ask if unknown.
2. **Write the design first** (in the sandbox folder `~/Sandbox\<agent-name>\DESIGN.md`): purpose, users, conversation starters, instructions draft, knowledge sources, actions/plugins, capabilities, what it must refuse, success criteria and test prompts.
3. **Build**:
   - Agent Builder / Copilot Studio (low-code): produce the exact texts and settings to paste (name, description, instructions, starters, knowledge URLs), step by step. The user clicks; nothing is published by Claude.
   - Declarative agent (pro-code): Agents Toolkit project with `declarativeAgent.json` (schema per the manifest page used), `instruction.txt`, `manifest.json`, plugin files. Validate JSON against the documented schema.
   - Custom engine / Foundry / Agent Framework: code project per the quickstart for the chosen language.
4. **Instructions quality**: follow `declarative-agent-instructions.md` and best practices (role, scope, tone, step structure, what to do when knowledge is missing, citations).
5. **Test**: write test prompts with expected behaviour (including out-of-scope and missing-data cases); for declarative agents consider the evaluations CLI.
6. **Publish**: only to the user's own scope first; organization catalog / admin approval only when the user decides.

## Rules for this user
- Knowledge on SharePoint: point to the sandbox site `https://{{tenant:tenant-name-1}}.sharepoint.com/sites/{{tenant:site-1}}` (library `CodSta`) while testing, unless the user pasted another site's link.
- Power Platform pieces (Copilot Studio, connectors, flows) go to the **Test** environment first (`https://{{tenant:dv-org-1}}.crm4.dynamics.com/`).
- Never put secrets in manifests or instructions; plugin auth via the documented auth types.
- Flag licensing/billing impact before any design that grounds on tenant data.
