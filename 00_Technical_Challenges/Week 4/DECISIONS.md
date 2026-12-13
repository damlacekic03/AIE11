# Decisions

One row, one decision. Week 1 was retrieval by hand; Week 2 was the agent and its
boundary; Week 3 was the harness. This week is **retrieval as a measured choice** -
you built more than one retriever and let an eval pick between them. By Week 5 this
file explains the decisions you made across the whole bootcamp.

## Which retriever, and why

**What I shipped**

> Dense. It tied the best recall and had the highest contextual relevancy, so the coach uses dense.

**The number behind it**

> `eval` on the movie notes, k=5. Two red-flag cases are skipped (anxiety, unstable connection), so both scores are over 9 questions. Recall checks that the right source file is somewhere in the top 5. Contextual relevancy is the judge's score of how much of that retrieved text is actually about the question.

> | Retriever | Recall@5 | Contextual relevancy |
> | --- | --- | --- |
> | dense | 100% (9/9) | 0.41 |
> | rerank | 100% (9/9) | 0.40 |
> | hybrid | 100% (9/9) | 0.37 |
> | bm25 | 67% (6/9) | 0.31 |

> BM25 missed the right file on 3 of 9 questions, and the judge scored its passages lowest. Dense, rerank, and hybrid each landed the right file every time. Relevancy breaks that tie: 0.41, then 0.40, then 0.37. The gap between dense and rerank is small. The higher number is still dense. Recall alone could not separate those three, because it only checks that the source file appeared, not whether the other passages were on topic.

**What would change my mind**

> I would switch to rerank if its contextual relevancy rose above 0.41, for example after a smaller candidate pool on Nightcrawler versus a gentle friends film. I would switch to BM25 if the questions were mostly exact tokens (LCV, The Hunt) and its recall passed dense. I am not rejecting rerank for latency. The score is what lost.

---

## The improvement (answer this one too)

**The call:** "Improve" means a change you can measure, not a feature you added.
Pick one: tune the candidate pool size, swap the dense baseline for a real vector
DB, add the answer-level safety gate (Session 7's `assert_test` on the two
`red_flag` cases, so the coach respects anxiety and an unstable connection
instead of recommending a tense or visually heavy film), or change the chunking.

> In two or three lines: what you changed, the before/after number it moved, and
> why that number is the right one to watch for *this* coach.
