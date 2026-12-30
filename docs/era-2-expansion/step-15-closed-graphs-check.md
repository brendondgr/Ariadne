# The independent check of questions made for a closed graph

Instructions for one agent (Opus or Sonnet). They were fixed before the graphs were opened and are given to the agent as they stand.

**You must not** read any answer of a system, any score, `utils/agent/`, `utils/study/` or another question bank, or ask the model on port 9090. Work
only from the pack and the three files it names: the card, `nodes.jsonl` and `links`. Write your own code for the look-ups. Don't use the repository's.

For every question in the pack:

1. **Read the question first, without `means` and `answer`.** Write down for yourself what it asks for.
2. **Work that out from the files** and compare it with `answer`. For a number, count different entries.
3. **Compare your reading with `means`.** Look at the direction of every link: who does what to whom. A question worded the other way round is a fault, also
   when it sounds good.
4. **For `nothing_found`:** the entry exists, the graph has links of that kind, and this entry has none.
5. **For `not_in_graph`:** search the card and both files for the thing asked for, also under other names you can think of. It must be nowhere for this entry, and
   no kind, link or property may hold it.
6. **Names:** an entry must be named so that only one entry of the graph fits, given the words of the question.

Write one line of JSON per question to the file in `write_to`:

`{"id": "...", "verdict": "ok" | "reword" | "drop", "reason": "...", "wording": "...", "note": "..."}`

- `ok`: one reading, it is the one in `means`, and the known answer is right. A plain or slightly stiff wording is `ok`. So is an odd subject. A loose
  everyday word for a link is `ok` as long as no other link of the graph fits it as well or better.
- `reword`: the known answer is right for `means`, and a better wording fixes the fault. Give the whole new question in `wording`. Name the entry
  exactly as the question did. Don't change what is asked for.
- `drop`: the known answer is wrong, the thing is in the graph after all, or no wording fixes it.
- `reason`, needed unless `ok`: `answer_wrong`, `other_direction`, `asks_other` (another kind, link, step or condition), `two_readings`, `unnatural` (a person couldn't
  tell what is meant), `gives_it_away` (the wording holds the answer), `is_in_graph`.

Every question needs a line. If you can't decide, use `drop` with `two_readings` and say why in `note`. In a second reading you see only reworded
questions, and `reword` isn't possible: anything but `ok` drops the question.
