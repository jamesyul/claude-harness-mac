---
name: recall
description: Finds what was said about a topic in OTHER Claude Code chats (shared chat memory, chatmem). Use when the user asks "what did I talk about X", "en qué chat hablé de...", "qué hablamos de...", "lo que vimos en el otro chat", "recuerdas cuando...", refers to a previous or parallel chat, or invokes /recall. Searches session notes and extracted chat text in one call, then reads the best note.
---

# Recall: search the other chats

Script: `~/.claude\chatmem\chatmem.py` (paths in `chatmem.json` next to it; notes in `~/SecondBrain\sessions\`)
Python: `~/AppData\Local\Python\pythoncore-3.14-64\python.exe` (call it directly, not `py`: the launcher adds ~0.5 s).

## Steps

1. **Build the search terms** from the question (4-12 terms). Notes are in English, chats are mostly in Spanish, so include both:
   - the key nouns in Spanish **and** English (firma / signature, aprobación / approval, conector / connector);
   - product, flow, site, ticket and connector names (DocuSign, DOCCON, CodSta, 99580);
   - a prefix form for families of words (`docu*`, `aprob*`).
   - Literal strings (error text, IDs, GUIDs, file names) go in `--exact "..."` instead.
2. **Run one search** (one call; the same line works in Bash and PowerShell; quote terms with spaces):
   ```
   ~/AppData/Local/Python/pythoncore-3.14-64/python.exe -I ~/.claude/chatmem/chatmem.py recall "term one" term2 ... [--exact "literal"] [--k 6]
   ```
   Output: `CONTEXT` blocks for the 2 best chats (note summary + the note lines that match, or the best chat passages when there is no note), then the ranked list with title, dates, topics, note path, text path and snippets.
3. **Answer from the CONTEXT blocks when they cover the question.** That is the normal case: no more tool calls. If a block says `Ingested into the wiki: [[Page]]`, the curated version is on that page: for the current state of something, read that page instead of the chat text.
4. **Only when detail is missing** (exact command, numbers, wording): read that note (Read tool), or Grep the chat text file shown in `text:` for the term with context (`-C 5`). Text lines start with `## user|assistant <timestamp>`. One extra call, not more.
5. **Check the wiki** when the question is about the current state of something: the topics link to wiki pages. The curated wiki wins; if a chat contradicts it, say so.
6. **Answer** short (about 5-10 lines unless the user asks for more), in the user's language:
   - cite each chat as `date - title` (and the note link);
   - say where each fact came from: session note, chat text or wiki;
   - give the session id only if the user wants to resume it (`claude --resume <id>`).
7. **Nothing found:** say so, and retry once with other terms (synonyms, other language, wider prefix). Never invent what another chat said.

## Notes
- Chats with fewer than 2 prompts and the current chat may have no note yet; their text is still searchable.
- A chat gets its note when it ends (SessionEnd hook) or at the next chat start (catch-up).
