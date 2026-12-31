# Status

**State:** done.

**Tests:** `uv run pytest` from a clean copy: 32 passed.

**Demo:** `uv run pathwhy demo`, offline, under a second, writes `demo/index.html`.

| Criterion | Evidence |
|---|---|
| 1. Every official case | `test_every_official_case`, 753 of 753 |
| 2. Counts per step, first empty step | `test_names_the_step_and_a_change_that_works`, `test_command` |
| 3. Changes are valid and find something | `test_every_change_offered_is_valid_and_finds_what_it_says`, `test_no_change_is_invented` |
| 4. Earlier mistakes | `test_the_wrong_step_can_be_earlier_than_the_empty_one` |
| 5. Tests explained part by part | `test_explains_a_test_that_nothing_passes` |
| 6. Refused addresses | `test_refused_addresses_say_where_why_and_what_instead`, `test_every_official_bad_address_is_explained` |
| 7. Score on unused documents | `scripts/plant.py`, `test_readme_numbers_match_the_results` |

The page was viewed at 1000 and 500 pixels wide.

**Known gaps**

- The planted mistakes and the tool have the same author. No real mistakes were collected.
- After the first score one limit was raised, and the same cases were scored again. The first score is the headline.
- Two mistakes in one address are not handled.
- Of the 270 official addresses that must be refused, 46 get a corrected address. The others get only the place and the reason.
