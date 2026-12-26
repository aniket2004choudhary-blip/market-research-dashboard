# Audit of the first version

Reviewed as a hiring manager who wanted to find a reason to say no. Each problem was reproduced on ten awkward survey files (`tests/stress_files.py`) before it was fixed.

| Rank | Problem | Effect | Fix | Test |
|---|---|---|---|---|
| 1 | Any 0 on Q2 counted as "no consent" | 60 of 100 people were left out, labelled "did not consent", when 0 meant "no children" | Only a label that says so counts as a refusal | `test_zero_is_only_a_refusal_when_the_label_says_so` |
| 2 | 99 = "Don't know" used as a score | A 1-10 rating averaged 22.2; 20% false promoters | Such codes stay in charts, not in averages | `test_dont_know_codes_are_not_scores` |
| 3 | Weights ignored | Wrong results for any weighted study | Weighted shares, means and NPS; tests use the effective base | `test_weights_change_the_answer` |
| 4 | Gaps called significant after hundreds of checks | Some "findings" were luck | Bonferroni correction | `test_random_data_rarely_gives_a_significant_gap` |
| 5 | Crash on typed answers such as "about 50" | No dashboard | Readable numbers kept, the rest reported | `test_typed_answers_are_read_or_reported` |
| 6 | Export crashed without a codebook | No PowerPoint | Fixed | `test_every_stress_file_runs_end_to_end` |
| 7 | Two multi-selects merged if names were alike | Wrong percentages | Grouped by question stem | `test_multi_selects_with_shared_first_word_stay_separate` |
| 8 | Column letters after Z became `[` and `\` | Unreadable tables | AA, AB and so on | `test_letters_continue_after_z` |
| 9 | Export could show an old filter's file | Wrong file sent to a client | Export tied to the current filter | Checked by hand |
| 10 | PowerPoint slides were pictures | Nobody could edit them | Real charts | `test_powerpoint_charts_are_editable` |
| 11 | Survey text was put into the page as HTML | A file could inject markup | Escaped | `test_formulas_and_html_are_defused` |
| 12 | "None" printed under every chart; title cut off | Looked careless | Fixed after opening the page in a browser. 67 tests had missed it | `test_sample_page_and_question` |

## Still weak

- Weighted significance uses an approximation (the Kish effective base), not a full survey-design method.
- The columns in a pick-all question are compared as if separate people chose them. Use those gaps as a guide.
- Rating scales are treated as evenly spaced when averaged. That is common, but it is a choice.
- There is one sample survey. Real files will find new problems.
