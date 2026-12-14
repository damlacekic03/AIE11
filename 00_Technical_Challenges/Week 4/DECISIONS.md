# Decisions

One row, one decision. Week 1 was retrieval by hand; Week 2 was the agent and its
boundary; Week 3 was the harness. This week is **retrieval as a measured choice** -
you built more than one retriever and let an eval pick between them. By Week 5 this
file explains the decisions you made across the whole bootcamp.

## Which retriever, and why

**What I shipped**

> Dense. It tied the best recall and had the highest contextual relevancy, so the coach uses dense. It returns 3 passages, not 5.

**The number behind it**

> `eval` on the movie notes, k=5. Two red-flag cases are skipped (anxiety, unstable connection), so both scores are over 9 questions. Recall checks that the right source file is somewhere in the top 5. Contextual relevancy is the judge's score of how much of that retrieved text is actually about the question.

> | Retriever | Recall@5 | Relevancy @5 | Recall@3 | Relevancy @3 |
> | --- | --- | --- | --- | --- |
> | dense | 100% (9/9) | 0.41 | 100% (9/9) | 0.50 |
> | rerank | 100% (9/9) | 0.40 | | |
> | hybrid | 100% (9/9) | 0.37 | | |
> | bm25 | 67% (6/9) | 0.31 | | |

> BM25 missed the right file on 3 of 9 questions, and the judge scored its passages lowest. Dense, rerank, and hybrid each landed the right file every time at k=5. Relevancy breaks that tie: 0.41, then 0.40, then 0.37. The higher number is dense. After that choice, dense was measured again at k=3: recall stayed 100%, relevancy rose from 0.41 to 0.50. The other three were not re-run at k=3. Recall alone could not separate dense, rerank, and hybrid, because it only checks that the source file appeared, not whether the other passages were on topic.

**What would change my mind**

> I would switch to rerank if its contextual relevancy rose above dense. A smaller candidate pool did not do that. I would switch to BM25 if the questions were mostly exact tokens (LCV, The Hunt) and its recall passed dense. I am not rejecting rerank for latency. The score is what lost.

---

## The improvement (answer this one too)

**The call:** "Improve" means a change you can measure, not a feature you added.
Pick one: tune the candidate pool size, swap the dense baseline for a real vector
DB, add the answer-level safety gate (Session 7's `assert_test` on the two
`red_flag` cases, so the coach respects anxiety and an unstable connection
instead of recommending a tense or visually heavy film), or change the chunking.

> I kept dense and cut the passages it returns from 5 to 3. Same 9 questions. Recall stayed 100% (9/9). Contextual relevancy went from 0.41 to 0.50. Relevancy is the number to watch: recall was already full, and it only checks that the right file appeared. The two extra passages were enough to keep the file in the list, and off-topic enough that the judge marked most of the text irrelevant. Three passages still hold the right file, and less of what the judge reads is filler. `search_notes` calls the retriever with k=3, so the measured cutoff is the one a question actually gets.

> Tuning rerank's candidate pool did not beat the shipped dense score. Recall stayed 100% at every pool size. A pool of 10 dropped relevancy to 0.36. A pool of 40 raised it to 0.44, above the pool of 20 and above dense at k=5 (0.41), and still under dense at k=3 (0.50). The pool stays at 20. That knob is not the improvement.

> | Candidate pool | Recall@5 | Contextual relevancy |
> | --- | --- | --- |
> | 10 | 100% (9/9) | 0.36 |
> | 20 | 100% (9/9) | 0.40 |
> | 40 | 100% (9/9) | 0.44 |
