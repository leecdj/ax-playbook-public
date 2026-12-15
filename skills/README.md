# Skills

Claude Code skills. Each folder has a `SKILL.md` whose `description` tells Claude Code when to load it. To use them, link each folder into `~/.claude/skills/` (see the root README). Scripts use only the Python and Node standard libraries.

| Skill | Stage | Job | Tests |
|---|---|---|---|
| [learning-material](learning-material/SKILL.md) | 01 | One-page industry primer for someone new to the client's work | 12 Python |
| [ax-discovery](ax-discovery/SKILL.md) | 02 · 03 | Question tree, live information map, the next question during a discovery meeting | |
| [consulting-slides](consulting-slides/SKILL.md) | 02 · 04 | Korean client slides and report pages | |
| [consulting-methods](consulting-methods/SKILL.md) | 02 · 04 · 05 | Which method at which stage, and the methods tried and dropped | |
| [ax-meeting](ax-meeting/SKILL.md) | 00 · 03 · 04 · 06 | Minutes from a transcript, quotes checked against the source, decisions and to-dos linked | 41 Python |
| [ax-data-pipeline](ax-data-pipeline/SKILL.md) | 04 | Tables from a client's file dump, tested against past jobs and with people | |
| [ax-harvest](ax-harvest/SKILL.md) | 03 · 08 | Moves lessons into skills, the template or the playbook after a client-word check | 28 Python |
| [decision-brief](decision-brief/SKILL.md) | any | Decision board for human checks | 26 Python, 22 Node |
| [ax-interview](ax-interview/SKILL.md) | any | Stakeholder interview notes with a 12-area coverage grid | 52 Node |
| [copydesk](copydesk/SKILL.md) | any | A page where a person edits only the wording of a multi-part draft | |
| [lane](lane/SKILL.md) | any | Sorts a request into a task type and runs it with the matching output format | |

Some skills mention paths from the private working repository (for example `templates/고객-CLAUDE.md` or `docs/decisions.md` inside a client repository). Those files are not part of this copy.
