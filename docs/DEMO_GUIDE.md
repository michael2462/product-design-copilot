# Demo Guide

A 3–5 minute live demo script, plus short answers to the questions an instructor is
likely to ask.

**Before you start** (5 minutes of setup, see `RUNBOOK.md`):

```powershell
docker compose up -d qdrant     # terminal 1
npx n8n                         # terminal 2 - workflow must be ACTIVE
python -m app.api               # terminal 3
```

Then open <http://127.0.0.1:5000/>, check the chip says **Connected**, and have these
ready in other tabs: the n8n editor (<http://localhost:5678>),
`docs/diagram_architecture.png`, and `docs/langgraph_visualization.png`.

> Have a **backup**: a screenshot or saved JSON of a successful full run. If the
> network or a quota fails live, you can still show the result.

---

## PART 1 — What I built (30–45 seconds)

> "I built a Product Design Copilot. You ask it a UX question, and it gives you a
> review that is grounded in a curated knowledge base of 82 UX principles — it is not
> allowed to answer from the model's memory, and every claim cites the source it came
> from.
>
> Then it automatically goes out to the web and finds real visual examples of the
> recommendation, and it can email that research to you.
>
> Under the hood: a LangGraph state machine with guardrails and a retry loop, RAG on
> a Qdrant vector database, a Flask API, and an n8n workflow that does the external
> actions."

---

## PART 2 — Ask a UX question

Type this into the chat:

```
My mobile signup flow has 7 steps and users often abandon it before completion.
What should I improve?
```

While it is running:

> "Behind the scenes, several things are happening in order. First an input guardrail
> asks: is this actually a product design question? Then a context check asks: is
> there enough detail here, or should I ask a clarifying question back?
>
> Then the real work. My question is turned into an embedding — a list of 1536
> numbers representing its meaning — and Qdrant finds the five most similar knowledge
> units out of 82 by cosine similarity. Because I said 'mobile', the retrieval also
> applies a metadata hint toward mobile-relevant units.
>
> Those five units are put into the prompt, and the model writes the review from
> those units only."

---

## PART 3 — Show the grounded answer

Point at the answer, then the source chips underneath it.

> "The answer has clear sections: what seems problematic, why it matters, and
> suggested improvements. Notice the bracketed labels like K1 and K2 — those are
> citations pointing at the specific knowledge units that were retrieved. The chips
> below are those sources, and they link to the original research pages: Nielsen
> Norman Group, Baymard, GOV.UK, W3C.
>
> That is what 'grounded' means: nothing here is the model's own opinion. And it is
> enforced, not just requested — an output guardrail checks the answer before it is
> shown. If the answer cited a label that was never retrieved, that is caught by a
> plain regular expression and the answer is regenerated."

Click **View retrieval details**:

> "This is the debug view — detected platform 'mobile', the category filter that was
> applied, and how many generation attempts it took. Normally hidden, because it is
> not part of the answer."

*(Optional, if you want to show a guardrail live: ask "Which crypto coin should I
buy?" — it replies with the scope message and does not run any research.)*

---

## PART 4 — Show the automatic visual research

Scroll to **"See how this is handled in practice"**.

> "This part ran automatically, with no button. Once the review completed, the
> frontend took the issue, the top principle, and the source URLs the review actually
> cited, and called my second endpoint.
>
> Flask forwards that to an n8n workflow. The workflow fetches each source page over
> HTTP, extracts image candidates and their captions from the HTML, and then OpenAI
> ranks them — choosing the best examples and writing the 'why it is relevant' and
> 'takeaway' lines you see here.
>
> So the review tells you what to change, and this shows you what it looks like when
> someone did it well."

Switch to the n8n tab and open the latest execution:

> "Here is the same run inside n8n — 16 nodes, and I can inspect the input and output
> of every one."

---

## PART 5 — Show the email action

Click **Email this research**, enter an address, send.

> "This is the external action. The workflow sends the research through Gmail, so this
> program changes state outside itself — a real email now exists in a real inbox that
> nothing in my code can undo.
>
> I deliberately put this in n8n rather than in Flask: the Gmail credential lives in
> n8n's credential store, and the exported workflow JSON contains only credential
> names, never secrets."

---

## PART 6 — Architecture

Show `docs/diagram_architecture.png`:

> "The browser talks only to Flask. Flask either runs the LangGraph review — which
> uses OpenAI for embeddings and text, and Qdrant for search — or forwards to n8n,
> which does the page fetching, the ranking and the Gmail send. Qdrant and the API
> run in Docker."

Show `docs/langgraph_visualization.png`:

> "This is the review workflow, and this image is generated from the compiled graph
> itself, so it cannot drift from the code. Nine nodes. Two of them are guardrails.
> The loops back into generation are the retry path: if the output guardrail or the
> evaluator rejects an answer, it is regenerated once with specific feedback. The
> budget is capped at two attempts, so it always terminates."

---

## PART 7 — Closing

> "What I learned: the interesting part of an LLM product is not the prompt, it is
> everything around it — retrieval quality, guardrails, what happens when a check
> fails, and how you keep answers traceable.
>
> Limitations: the knowledge base is 82 units, so very niche questions retrieve
> loosely related material. There is no conversation memory — each question is
> independent. Visual extraction depends on how each source page is built, and some
> sites block image hotlinking. And every review costs several model calls, so it
> takes 10–30 seconds.
>
> For a V2: conversation memory so follow-ups keep context, a reranker model to
> improve retrieval precision, caching so repeated questions are instant, and
> evaluation against a fixed question set so I could measure whether a prompt change
> actually made things better."

---

## Common questions from the instructor

**Why RAG?**
Because the requirement is advice you can trace to a source. A plain model answer
cannot be verified and may invent research. RAG retrieves real documents first and
the answer cites them.

**Why LangGraph?**
The flow has real branches (in scope? enough context? answer approved?), a retry loop
with a shared budget, and several terminal states. A state machine makes that explicit
and inspectable, instead of hiding it in nested `if`s. The diagram is also generated
from the compiled graph.

**Why not just call ChatGPT once?**
One call gives you no guarantee about sources, no scope control, and no second chance
if the answer is weak. I have an input guardrail, grounded retrieval, an output
guardrail, an evaluator, and one bounded retry — that is five checks a single call
does not have.

**What does Qdrant do?**
It is a vector database. It stores the 82 embeddings with their metadata, and finds
the nearest vectors to a query by cosine similarity. It also filters by metadata —
that is what lets me bias retrieval toward, say, accessibility units. Qdrant itself is
not AI; it is search and storage.

**Where is ML used?**
Embeddings (`text-embedding-3-small`) and the chat model (`gpt-4.1-mini`), used in six
places: input guardrail, context analysis, clarification, generation, output guardrail,
evaluation — plus candidate ranking inside n8n.

**Did you train a model?**
No. I use pre-trained OpenAI models through the API. No training, no fine-tuning. The
"custom" part is the knowledge base, the retrieval design and the workflow around the
models.

**What is chunking?**
Splitting source material into retrievable pieces. In my project one knowledge unit is
one Markdown file is one chunk is one vector, because the units are already short and
self-contained. So no text splitter — and a citation always points at a whole readable
document.

**Why metadata filtering?**
Pure semantic search sometimes returns something generally similar when a better
targeted unit exists. If the question clearly mentions accessibility or mobile, I add a
Qdrant filter and small ranking bonuses. It is conservative: ambiguous questions get no
filter, and the best plain semantic hit is always kept.

**Why n8n?**
The visual research is I/O automation — fetch pages, parse, rank, email — and the email
is an external state change. A visual workflow is easier to show and change than more
Python, it keeps Flask thin, and each run is inspectable node by node.

**Why Flask?**
I needed one small HTTP layer: serve the UI, validate input, call the graph or n8n, map
errors. Nothing needs async or a bigger framework.

**What are guardrails?**
Checks that protect the system at its edges. Input: is this in scope, and is someone
trying to override my instructions? Output: is the answer empty, does it cite a label
that was never retrieved, does it stay in scope, is every claim supported? Both treat
user text as data, never as instructions.

**What happens if context is missing?**
Two different cases. If the *question* is too vague, the graph stops and asks one
clarifying question — status `needs_clarification`, and no research runs. If *retrieval*
returns nothing, the graph raises rather than answering ungrounded.

**What happens if OpenAI fails?**
`/review` returns a 500 with a fixed, safe message and the UI says the copilot is not
responding. Raw provider errors are never forwarded, because they can contain the API
key. If only the *output validator* call fails, the answer is treated as not approved —
a broken validator never authorises an answer.

**What is Docker doing?**
`docker compose up -d` runs Qdrant with a persistent volume and the Flask API, built
from the Dockerfile, waiting for Qdrant's healthcheck. It makes the setup reproducible
on any machine. n8n stays outside the stack because it owns its own credential store.

**What changes state in the external world?**
The Gmail send from n8n. Everything else is a read: HTTP GETs of public pages, model
calls, and vector search. Writes to Qdrant only happen during ingestion, which I run
manually.

**What would you improve in V2?**
Conversation memory, a reranker for retrieval precision, caching of repeated questions,
and an evaluation set so prompt or retrieval changes can be measured rather than
guessed at.
