# Evals: does "ask your data" pick the right calculation?

42 questions, each with the calculation a careful analyst would choose. A case passes only if the operation, question, answer, filter and split are all right.

| Version | 30 development questions | 12 held-out questions |
|---|---|---|
| First rules | 8 | 1 |
| Improved rules | 30 | 11 |

**The honest number is 11 of 12.** The rules were improved while looking at the 30, so 30 of 30 mostly shows that the known mistakes were fixed.

**The one miss:** "What do users of Product X rate its efficacy?" The rules did not see that "users" limits who is counted.

## What changed between versions

1. Everyday words map to survey words (women to Female, cost to price).
2. "Among" and "in the" are read as filters; "by" and "which" as splits.
3. Questions the survey cannot answer are refused instead of guessed.

## Limits

- Both versions are keyword rules, not an AI model. Claude mode uses the same tests (`python evals.py --claude`) but **has not been scored**, because that costs money.
- The first version was deliberately simple, so the jump looks large.
- One person wrote the questions and the code, using one survey. Expect real users to score lower.
