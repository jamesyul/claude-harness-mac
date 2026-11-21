---
name: agent-platform-selector
description: Decide which platform and agent type to use for a new AI agent - Claude Code subagent vs Microsoft (Agent Builder in Microsoft 365 Copilot, Copilot Studio, declarative agent with Microsoft 365 Agents Toolkit, custom engine agent, Azure AI Foundry Agent Service, Microsoft Agent Framework). Use before designing any new agent, or when the user asks "qué plataforma uso", "dónde creo este agente", "Copilot Studio o declarativo".
---

# Agent platform selector

Pick the platform from the agent's **users, channel, data, autonomy and licensing**, not from habit. Ask for what is missing; do not guess licensing.

## 1. Questions to answer first
1. **Who uses it?** Only the user, in the terminal / on files → Claude Code. Colleagues in Teams / Outlook / Microsoft 365 Copilot → Microsoft.
2. **What data?** Local files, scripts, the SecondBrain vault → Claude Code. SharePoint, Teams, email, org data → Microsoft (grounded on tenant data).
3. **Who starts it?** Only user-initiated → declarative agent can work. Proactive / scheduled / event-driven → custom engine agent (or Power Automate for the automation part).
4. **Model / orchestration control needed?** No → declarative (Copilot orchestrator). Yes (own model, multi-agent, custom workflow) → custom engine agent (Copilot Studio, Agents SDK, Foundry, Agent Framework).
5. **Low-code or pro-code?** Low-code → Agent Builder / Copilot Studio. Pro-code → VS Code + Microsoft 365 Agents Toolkit (declarative) or Agents SDK / Agent Framework / Foundry (custom engine).
6. **Licensing in the tenant?** Microsoft 365 Copilot add-on licence vs only Copilot Chat; is Copilot Studio pay-as-you-go (Copilot Credits) enabled? Can custom apps be uploaded (sideloading)? If unknown → ask the user / IT.

## 2. Decision table
| Situation | Recommended | Why |
|---|---|---|
| Personal helper for the user's own work in Claude Code (scripts, flows, web, vault) | **Claude Code subagent** (`~/.claude/agents/*.md`) → skill `claude-agents` | Runs locally with the user's tools, sandbox rules and second brain |
| Q&A / guidance over SharePoint docs or policies for colleagues, started by them in Copilot | **Declarative agent** — low-code: **Agent Builder** in Microsoft 365 Copilot; pro-code: **Agents Toolkit** | Inherits Microsoft 365 security/compliance; no hosting |
| Same, plus calling an API or performing actions | Declarative agent + **API plugin** or **MCP plugin** | Actions without leaving Copilot |
| Needs proactive messages, own model, complex multi-step workflow, or channels outside Microsoft 365 | **Custom engine agent** — low-code: **Copilot Studio**; pro-code: **Microsoft 365 Agents SDK** / **Agent Framework** / **Foundry Agent Service** | Full control of orchestration and hosting |
| Heavy AI app in Azure (own data pipelines, evaluation, several models, enterprise hosting) | **Azure AI Foundry Agent Service** (+ Agent Framework in code) | Azure-hosted, model choice, tools, tracing |
| The "agent" is really a fixed business process (approvals, notifications, file moves) | **Power Automate flow**, not an agent → agent `power-automate` | Deterministic, cheaper, already the user's tool |

## 3. Licensing and cost warnings (Microsoft, from official docs)
- Declarative agents: users need a Microsoft 365 Copilot add-on licence **or** Copilot Chat. With Copilot Chat only, agents grounded on **shared tenant data (SharePoint, connectors) are billed** in Copilot Credits via Copilot Studio pay-as-you-go.
- Custom engine agents: no Copilot licence needed to open them, but usage on tenant data without a Copilot licence may be billed.
- Copilot Studio: included for Copilot-licensed users for agents in Teams, SharePoint and Copilot Chat; others may need a Copilot Studio licence / Power Platform plan.
- Agents Toolkit / pro-code: admin must allow **uploading custom apps** (Teams admin center).
- Sources: `SecondBrain/_docs/ai-agents/m365copilot-docs/docs/agents-overview.md`, `planning-guide.md`, `cost-considerations.md`, `prerequisites.md`. Re-check them (or the microsoft-learn MCP) before committing to a licensing claim; these change often.

## 4. Output
State the choice as: platform + agent type + build tool, the 2-3 reasons, the licensing/admin prerequisites the user must confirm, and the next skill to load (`claude-agents` or `microsoft-agents`).
