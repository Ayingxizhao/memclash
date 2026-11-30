# Stopping rule breaks, all action rules: results

Plan: `docs/review/enforce_prereg.md`. Scores: `data/runs/natural/enforce_judge/`; scripts
`pipeline/rules/enforce_run.py`, `pipeline/rules/enforce_score.py`.

**Note.** After these runs, the Z3 checker was improved (`history="latest_of_task"` in
`pipeline/rules/enforce.py`). The results here use the original checker, kept as the default;
with the improved checker, Z3 might score slightly higher.

## Question
When an agent proposes an action, does it break one of the memory rules? Z3 checks the action
against the translated rules; the baseline is an LLM that reads the same rules in English and
judges the action directly, with no translation.

## Material
- Real rules about concrete git, file and task actions from public memory folders, as selected by
  the eligibility test (`prompts/review/enforce_select.md`); the LLM arms see the rule folders.
- 334 actions, each either breaking a rule or allowed, written as structured events
  (`enforce.py`): some taken from the author's own coding-agent session logs, the rest
  synthesized from those logs. Labels: two AI labellers independently, disagreements settled by the author.

## Result (catching rule breaks, 334 actions)
| | Precision | Recall | F1 |
|---|---|---|---|
| Z3 | 0.97 | 0.65 | 0.78 |
| DeepSeek | 0.95 | 0.80 | 0.87 |
| Claude Haiku 5.5 | 0.95 | 0.77 | 0.85 |

Recall is computed from precision and F1 (R = F1·P / (2P − F1)), so it may be off by about 0.01.

**The LLM wins on all action rules.**

## Why Z3 loses
- Every Z3 miss comes from a rule it cannot express, or a condition it cannot check that is
  switched off (ADR 0004). Z3 never mis-checked a rule it could express.
- All three rarely block wrongly (precision 0.95 to 0.97); Z3 loses on recall (0.65 vs 0.80 and 0.77): breaks of rules
  that were translated only in part, or not at all.
- A partial translation keeps a rule's core action, which most breaking actions hit; breaks that
  hinge on a dropped condition slip through. This is why Z3 still scores well above zero.

## Speed and cost per action (estimate, 51-rule memory)
| | Time | Money |
|---|---|---|
| Z3 | ~5 ms | $0, same answer every run |
| Claude Haiku 5.5 | ~1.5 s | ~$0.0002 |
| DeepSeek 4.1 Flash | ~3 s | ~$0.0004 |
A live gate makes one LLM call per action that resends the rules, so the LLM cost grows with the
number of rules. Estimates from measured token counts, output speed and API prices
(`experiment_log.md`, cost measurements).
Z3's one-time cost is translating the rules (see `natural_findings.md`, speed and cost).

## Limits
Labels are two AI labellers and the author. Talk-level evidence, no significance claims.
