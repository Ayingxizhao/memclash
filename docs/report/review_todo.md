# Report review: to-do

Source: independent reviews by Codex, Gemini 4 Neon (agy) and Claude, 2026-11-29.
Ratings: Codex 5/10, Gemini 4/10, Claude 5/10.
Full reviews: scratchpad `review/` (codex_review.md, gemini_review.md, claude_review.md).

Red text in report.tex = changed in the current round; earlier rounds are black.
Status: [x] done, [~] planned or waiting on a decision, [ ] not started.

## Done
- [x] 3.4 live runs: counts fixed (3 conditions x 10 + 2 gated x 5 = 40 runs); "flagged all 8" marked
      as a replay over the 30 ungated runs, "blocked all 4" as live. Source: hidden_rules_results.md.
- [x] 3.2: merged the repeated paragraphs (Gemini's version).
- [x] 3.3 clash study: 2-clash comparison replaced. Z3 14 of 42 with 2 false alarms (the 28 missed
      are not expressible), whole-folder LLM 39 of 42 with no false alarms. Introduction updated to match.

- [x] Results order: 3.2 Detecting clashes, 3.3 Preventing rule violations, 3.4 Live agent runs.
- [x] 3.3 and 3.4 openings: offline test on log-based events vs. a live agent. Source of the
      334 actions recorded in docs/review/enforce_results.md.

- [x] Expressible rules reframed: translation compiles fully without unknown facts (author re-run,
      same 101 actions and F1). Recorded in docs/review/boundary2_results.md.
- [x] 3.4 set-up simplified to 30 runs without the gate and 10 with it.

- [x] Limitations: "42 clashes, 22 of them labelled in detail".

- [x] Method fixes from the Codex/Gemini check (2.2-2.5): bounded earlier steps, W(e)/N(e) notation,
      may_do per command, unknown facts only in where, joint C(e) with earlier steps, sigma defined,
      clash formula with C_r, pair check vs joint check, new exception example, gate does not enforce must_do.

## Planned or waiting on a decision
- [~] (in report, red, author approved, pending verification below) Method formal details, taken from `pipeline/rules/`:
      2.2 event fields and the four clause types with their Z3 meaning;
      2.4 the exact clash query, possible clash vs. exception, and the fix for the "no single action
      ... finds an action" wording;
      2.5 how a tool call becomes events, including chained shell commands.
- [x] Verify the Method logic in 2.2, 2.4 and 2.5 with Codex and Gemini 4 Neon (agy): check the
      clause semantics, the clash query and the gate assignment against `pipeline/rules/`
      (vocab.py, model.py, pair.py, group.py, enforce.py). Author approved the text otherwise.
- [~] (in report, red, awaiting author feedback) Ablation subsection in place of 2.1 "What we tried first". Motivations move into 2.2 and 2.3.
      Comparisons: open vs. fixed vocabulary (0 of 10, ADR 0002); dropping vs. keeping unknown
      conditions (20 false clashes to 0, ADR 0004); one-step vs. two-step (no number in the records).
- [~] Labellers: naming, agreement, overlap with the judges, "two reviewers" vs. "AI labellers".
      The author handles this.
- [~] 3.3 open questions:
      - add the 42-clash numbers to docs/review/natural_findings.md;

## Experiments (need data)
- [x] 1. Precision and recall for all methods on both sets, in Table 1 (recall from P and F1). 3.3 text updated.
- [ ] 2. Protocol details in 3.1: how actions were made, class balance, judge prompts.
- [skip] 3. Cost table method note; why re-reading 51 rules costs ~50x one gate call.
- [skip] 4. Uncertainty intervals.

## Wording
- [ ] 5. Conclusion: add 0.78 vs. 0.87/0.85; tie the 5 ms figure to the 51-rule memory.
- [x] 6. Exactness claims: "the verdict of Z3 was exact" -> "no solver error was observed".
- [x] 7. Introduction: anchor "our trial" to 3.4, full model names at first mention, a bridge
         sentence before policy as code, a sharper research question.
- [x] 8. Move "every verdict counts as a flag" from 2.4 to 3.3.
- [x] 9. Terminology: one of false flag / false alarm / false positive; one of clash / conflict.
- [x] 10. Hard-coded "Section~2"; add a short Method roadmap.
- [x] 11. Figure 1: add the "exception" verdict.
- [x] 12. Conclusion: "credential files" -> "a file forbidden by a rule".

## Framing
- [ ] 13. Related work, including recent agent-guardrail work.
- [ ] 14. DeepSeek is both the translator and a baseline judge.
- [ ] 15. Cost table: the "Z3" row for adding a rule includes an LLM translation call.
- [ ] 16. Live runs used Claude Code, while the released extension is for Pi.
- [ ] 17. Hybrid Z3 plus LLM fallback (suggest skipping, it repeats a claim the author cut).
- [ ] 18. Author placeholder in the title block.

## Notes
- Method section needs more attention overall (author).

## Round 2 review (Codex 5, Gemini 4, Claude 4), kept for later
Full reviews: scratchpad `review2/` (codex_review.md, gemini_review.md, claude_review.md).
All three:
- [ ] A. Expressible subset defined by our own translator; Conclusion reports only 0.97 (wording).
- [ ] B. Labellers unnamed, no agreement, author breaks ties (author facts).
- [ ] C. Design/test overlap: schema from first 100 of 200 folders; how 56 clash repos chosen (author facts).
- [ ] D. Clash accounting: "all 28 not expressible" from 22 labelled; lenient scoring; 3 errors vs 2 false alarms (wording).
- [ ] E. Live runs: "two live conditions" undefined; replay vs live mixed; false-alarm denominator (wording).
- [ ] F. Determinism ignores LLM translation (wording).
- [ ] G. 334 actions: real vs synthesized counts, class balance (author counts).
Two of three: "never dropped" vs "omitted condition"; "finitely many situations"; shell-pattern bypass;
"each planned before its runs".
One, easy: contribution (ii) live LLM comparison overclaim; must_do not enforced; "real action rules";
novelty claim vs permission settings; cost table 3 s vs 3 min.
Skip: new baselines, three-rule clashes, intervals.
