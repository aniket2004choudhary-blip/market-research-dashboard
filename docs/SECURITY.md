# Attack notes

| Attack | What happens | Test |
|---|---|---|
| A file that is not Excel, or is empty | A plain message, no crash | `test_not_an_excel_file`, `test_empty_sheet_and_unmatched_codebook` |
| Zip bomb: a small file that unpacks to gigabytes | Refused before it is opened (limit 400 MB unpacked, 50 MB uploaded) | `test_zip_bomb_is_refused` |
| HTML or script inside an answer | Shown as text | `test_formulas_and_html_are_defused` |
| A CSV answer starting with `=` | Stored as text, so Excel does not run it | same test |
| "Ignore your instructions" typed as a question | No calculation matches, so it is refused | eval case 29 |
| Instructions hidden in the codebook | They are passed as data. The model can only return a plan with fixed fields, and code checks the plan | `test_bad_plans_are_refused` |
| A question that tries to close its own tag | `<` and `>` are escaped | `test_question_cannot_close_its_tag` |
| The model invents a number or adds a link | The sentence is replaced with the calculated fact | `test_invented_numbers_and_links_are_replaced` |
| Asking for names of respondents | Names, IDs, comments and rows are never sent to the model | `test_no_respondent_data_leaves_the_app` |
| An error that exposes a key | Only the error type is shown | `test_claude_failures_fall_back_without_leaking` |

## Leaked keys

No key is stored in this repo. `.streamlit/secrets.toml` is ignored by Git. If a key is ever committed, revoke it first; deleting the file does not remove it from history.

**Do not add a Claude key to a public demo.** Any visitor could switch Claude mode on and spend your money.

## Not covered

- No login or rate limit. Do not upload confidential surveys to a public demo.
- Claude mode was tested with a stand-in client, never the live service.
- Question wording and answer options do go to Claude in that mode. Those can be confidential too.
