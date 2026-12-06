# ISSUES — EXP-2026-11-024

1. **The scorer was corrected after the measured half had been scored once.** The protocol defines
   a "what is X" question as right when the entity is returned and the answer is not an abstention.
   The scorer first also counted an abstained what-is answer as right (it reused the strict "exact"
   flag, which is true when nothing is returned and the gold lists no related entity). First
   scoring: F0 134, Default 240, Strict 248 right; fast accuracy 0.806 and 0.848. Corrected to the
   protocol's text: 112, 213, 221; 0.789 and 0.830. Every configuration is scored the same way and
   every prediction's outcome is the same under both. The tuning-side figures quoted in the
   protocol (245, 195 of 233, 194 of 223) were computed with the first scorer; under the corrected
   one they are 214, 189 of 233 (0.811) and 188 of 223 (0.843).
2. **An answer that carries an abstention note is counted as an abstention,** as in
   EXP-2026-11-023. Four what-is answers that return the right entity with such a note are counted
   wrong for that reason, under every configuration.
3. **Four of the five wrong relation-choice answers are an id spelling.** The registered rule maps
   an ATT&CK taxonomy entry's storage id to the id the pipeline reports. It did not cover other
   taxonomies: CAPEC-168's OWASP entry is returned as `OWASP ATTACKS:WINDOWS ALTERNATE DATA STREAM`
   and the gold holds `capec:taxonomy:OWASP_ATTACKS:WINDOWS_ALTERNATE_DATA_STREAM`. They are counted
   wrong as registered. Counted right, the relation choice is 103 of 104 and Default's fast
   accuracy 195 of 242 (0.806). H7 fails either way on the registered count; no gate changes.
4. **Part 2 used the fallback decision model.** pplx-decider on `:7500` was not listening on
   2026-11-26. d3-lite ran alone. The pplx run was done on 2026-12-06, after the experiment was marked complete, with the same script and candidate lists; it is reported beside d3-lite's in RESULTS § 2 and changes no outcome.
5. **One connection is in the listener's log,** at 13:44:09, before the first run started at
   13:45:40. It is the experimenter's own check that the listener was up.
6. **The router is applied around the pipeline** (`utils/agent/fast_path.py`), by the harness. The
   request's `mode`, the ask outcome and the `fast_path` log event are not wired into the API, so
   the run-log guarantees were not checked.
7. **The look-up replay of the plan was not possible:** no saved model run records its look-up
   calls (EXP-2026-11-023). Part 3's small proof stands in for it.
8. **`code.dirty` is true:** the scorer correction (issue 1), the proof-set builder and the Part 2
   script were written after the pre-registration commit. No file under `utils/` changed between
   that commit and the runs.
9. **Part 3 is one sitting per arm.** Two identical off runs disagree on 16 (`T-lazy`), 18
   (`T-full`) and 38 (`T-lazy-G`) of 390 questions, so the on-against-off differences in § 5 are
   not separated from variation. The gate was written with that in mind; H9's wording bound (+2)
   was not, and is smaller than the spread between two off runs on the same wording (up to 5).
10. **The sittings overlapped.** The Gemma chain and the Qwen chain ran at the same time from 15:21
    to 17:22, against the protocol's "one setup at a time". They use different models behind the
    relay, and model-less answers stayed at 3 or fewer during the overlap. Gemma's `on` run, taken
    after it, has 8.
11. **Token totals and the prompt hash were not recorded** by the harness for Part 3; the manifest
    holds null for them.
