# AI Industrial Troubleshooting Assistant

A Streamlit app that helps maintenance, robotics and automation engineers find possible causes and diagnostic checks for industrial machine faults.

> **Status:** v5 complete. The app answers an error code from a short list of verified fault records and from the full text of the manufacturer's troubleshooting manual. For a fault description in the engineer's own words, it finds the closest manual sections with hybrid search and writes a short answer from them with an LLM, citing the manual section and page behind every statement. Both steps are measured against 30 test questions. After the repair, the engineer records it in a maintenance report, downloads it as a PDF, and sees it again the next time the same fault comes up.

## The problem

When a machine stops, the information needed to fix it is usually spread across equipment manuals, alarm lists and old maintenance records. Finding the right page takes time, especially when no experienced engineer is around.

## What it does

- Takes the manufacturer, equipment type, controller model (optional), error code, operating conditions (optional) and a fault description
- Needs the manufacturer and equipment type, plus an error code, a fault description or both, and lists whatever is missing before searching
- Matches the error code while ignoring capital letters and extra spaces, and narrows the results by controller model when one is given
- Shows a matching fault record as a card with its possible cause, what to check, the recommended action and the manual page it came from
- Shows the manufacturer's own text for the code, with the manual title, revision and page, even when there is no fault record for it
- Searches the manual by the fault description and shows the three closest sections, ranked, each with its page, leaving out any section already shown for the error code
- Keeps description results to the entered equipment, so a question about one manufacturer never gets another manufacturer's manual
- Writes a short answer to a fault description from the manual sections it found, citing each statement by section, and lists the sources with their pages
- Says when the sections found do not describe the problem, instead of answering from them anyway
- Hides an answer that cites a section it was not given, or cites none
- Has an online switch, so no fault details leave the laptop at a site that does not allow it
- Keeps working without a network, an API key or free quota: the answer is left out with a plain reason, and the manual results are still shown
- Says clearly when nothing matches
- After the repair, takes a maintenance report: engineer, site, line and robot ID, root cause, actions taken, parts replaced, downtime, result and any follow-up, with the equipment and fault filled in from the search
- Pre-selects the manual sections used for the repair (the ones the answer cited, otherwise the error code's own section, otherwise the closest match) and lets the engineer remove any that did not apply
- Lists whatever is missing before saving, and asks for a follow-up whenever the result is not *Fixed*
- Saves each report once and offers it as a PDF with a signature line, to share or print
- Shows earlier reports for the same equipment and fault above the results, newest first, so the last fix is the first thing the engineer sees
- Clears the last repair's details when a new search starts and keeps only the engineer's name, so one robot's repair is never filed against another

## Data

### Fault records

`data/fault_records.csv` holds five faults from ABB's *Operating manual - Trouble shooting, IRC5* (document 3HAC020738-001, Revision K), each a short summary in my own words with the page it came from:

| Error code | Fault | Manual page |
| --- | --- | --- |
| 71058 | Lost communication with I/O unit | 315 |
| 20010 | Emergency stop state | 103 |
| 20252 | Motor temperature high, DRV1 | 122 |
| 50204 | Motion supervision | 290 |
| 38213 | Battery charge low | 172 |

### Manuals

`data/manuals.csv` lists the manuals the app reads, with their document ID and revision. The PDFs themselves are not in this repository because they are copyrighted. The ABB manual can be downloaded from [ABB's library](https://library.e.abb.com/public/e6617595547fc6c2c1257cc5004451bd/Operating%20manual_Trouble%20shooting_3HAC020738-001_revK_en.pdf) and saved as `data/manuals/ABB_IRC5_Troubleshooting_3HAC020738-001_RevK.pdf`.

A build step reads each manual, checks it is the listed revision, removes page headers, footers and copyright lines, and splits it into one section per event message or numbered heading. For the ABB IRC5 manual that gives 3,521 event messages and 40 numbered sections, saved to `data/processed/manual_sections.jsonl`. A second build step turns each event message into a vector for search by meaning. Both files are kept out of Git because they are built from the manual's text.

### Test questions

`evaluation/test_questions.csv` holds 30 fault descriptions written in the words an engineer might use on the shop floor, each with the event code that answers it. Where the manual has more than one fitting event, the others are listed as also accepted. A test checks that no question contains its event's title word for word, so the search cannot score by simply matching the title back.

### Maintenance reports

Saved reports go to `data/reports/report_history.jsonl`, one report per line. New reports are added to the end and old ones are never rewritten. The file holds a site's own records, so it is kept out of Git, and it is never sent to the LLM. A damaged line, for example from editing the file by hand, is skipped and counted instead of stopping the app. Each report keeps its time with its time zone, so reports from sites in different countries still sort in the right order.

## How it works

`app.py` only draws the screen. The logic lives in the `troubleshooter` package, so it can be tested without starting the app:

- `knowledge_base.py` loads and checks the fault records
- `search.py` checks the inputs, matches fault records and manual sections by error code, and filters description results to the entered equipment
- `manual_reader.py` reads a manual page by page with its printed page numbers and checks its revision
- `sections.py` splits the pages into event messages and numbered sections
- `manual_store.py` runs the build for every listed manual and saves or loads the sections
- `formatting.py` turns the extracted text back into readable paragraphs and steps
- `keyword_search.py` ranks sections by the words they share with the description (BM25, with stemming so "stopped" also finds "stop")
- `vector_search.py` builds and saves a vector for each section with the `BAAI/bge-small-en-v1.5` model and ranks sections by meaning
- `hybrid_search.py` merges the two rankings with reciprocal rank fusion, so a section that both searches rank high comes first
- `evaluation.py` runs every search method on the test questions and reports how often the right section comes back
- `answers.py` builds the question for the LLM from the top three sections, numbered, checks the citations in its reply, and tries a list of models in order until one answers
- `gemini_llm.py` connects to Google Gemini, with a 20-second timeout, automatic retries when the servers are busy, and a plain reason for every failure
- `llm_setup.py` chooses which models may answer in this run, depending on the online switch and the settings
- `answer_evaluation.py` asks the LLM the test questions and checks what it did with the sections the search gave it
- `maintenance_report.py` holds a maintenance report and checks it for missing or invalid fields
- `report_pdf.py` turns a report into an A4 PDF with fpdf2
- `report_history.py` saves and loads the reports and finds earlier ones for the same equipment and fault

Error codes are matched exactly, because a code is either right or wrong. Search by meaning is only used for descriptions, where the engineer's words rarely match the manual's. For the same reason, the LLM answer is only written for a description: an error code already leads to the exact section.

The LLM is told to answer only from the numbered sections and to cite them like `[1]`. The page numbers shown to the engineer come from the app's own data, never from the LLM, so a page number can never be invented.

An earlier report counts as the same fault when it is for the same manufacturer and equipment type, and its error code or one of the manual sections it used matches the current search. That is why the engineer confirms the sections used: a section that did not apply would bring the report back for the wrong fault.

```text
Industrial_troubleshooting_assistant/
├── app.py
├── troubleshooter/
│   ├── answer_evaluation.py
│   ├── answers.py
│   ├── evaluation.py
│   ├── formatting.py
│   ├── gemini_llm.py
│   ├── hybrid_search.py
│   ├── keyword_search.py
│   ├── knowledge_base.py
│   ├── llm_setup.py
│   ├── maintenance_report.py
│   ├── manual_reader.py
│   ├── manual_store.py
│   ├── report_history.py
│   ├── report_pdf.py
│   ├── search.py
│   ├── sections.py
│   └── vector_search.py
├── data/
│   ├── fault_records.csv
│   └── manuals.csv
├── evaluation/
│   ├── answer_results.csv
│   └── test_questions.csv
├── tests/
├── .env.example
├── pyproject.toml
└── requirements.txt
```

## Getting started

Requires Python 3.14. The commands below are for Windows PowerShell, run from the project folder. If `python --version` shows a different version, create the virtual environment with the full path to a Python 3.14 `python.exe` instead.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Download the manual into `data/manuals/` (see [Manuals](#manuals)), then build the sections and their vectors, and start the app:

```powershell
python -m troubleshooter.manual_store
python -m troubleshooter.vector_search
streamlit run app.py
```

The first vector build downloads the embedding model from Hugging Face and then takes a minute or two on a laptop CPU. After that the model loads from the saved copy, so the search needs no internet. The app opens in the browser at `http://localhost:8501`. Without the manual it still runs on the fault records alone, and without the vectors it still answers error codes; in both cases it shows which build step is missing. The first search by description takes a few seconds while the model loads.

For the LLM answers, create a free Gemini API key in [Google AI Studio](https://aistudio.google.com/app/apikey), copy the example settings file and put the key in it:

```powershell
Copy-Item .env.example .env
```

`.env` is ignored by Git, so the key never reaches the repository. `GEMINI_MODEL` in the same file chooses the model and defaults to `gemini-3.5-flash-lite`. Without a key, the app works as before and says that the answer needs one.

To run the tests:

```powershell
pytest -v
```

The tests cover the fault records, the search, the manual reader, the section splitter, the build steps, the text formatting, the three search methods, the scoring, the LLM answers, the maintenance report, its PDF and history, and the screen itself through Streamlit's `AppTest`. The LLM tests use a stand-in model, so they need no key, no network and no quota, and the screen tests save their reports to a temporary file, never the real history. Tests that need the ABB manual or the built files skip automatically on a machine where those files are missing.

## Evaluation

### Search

To compare the search methods on the 30 test questions:

```powershell
python -m troubleshooter.evaluation
```

It always runs keyword search. Vector and hybrid search run for each model whose vectors have been built. To include the second model, build its vectors first with `python -m troubleshooter.vector_search sentence-transformers/all-MiniLM-L6-v2`.

Results on the ABB IRC5 manual (3,521 event messages):

| Method | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- |
| Keyword search (BM25) | 47% | 73% | 73% | 0.58 |
| Vector search, bge-small | 43% | 63% | 70% | 0.53 |
| **Hybrid, BM25 + bge-small** | **57%** | 67% | 70% | **0.62** |
| Vector search, MiniLM | 33% | 60% | 70% | 0.47 |
| Hybrid, BM25 + MiniLM | 43% | 63% | 73% | 0.55 |

- **Hit@k** is the share of questions where the right section is in the top k results.
- **MRR** (mean reciprocal rank) scores each question 1 for a right answer in first place, 1/2 in second place and so on, and 0 if it is not in the top 5, then averages the scores.

What the results show:

- Hybrid search with bge-small puts the right section first most often and has the best MRR, so the app uses it for descriptions.
- Vector search alone does not beat keyword search on this manual. The manual's text is short and full of exact technical terms that keyword search matches well.
- With 30 questions, one question is worth 3.3 points, so differences of one to three questions may be chance. The fusion settings were left at their standard values rather than tuned on these questions, so the results are not fitted to the test.
- Five questions are missed by every method. These show where the search needs to improve.

### LLM answers

To check the LLM answers on the 30 test questions (30 requests to Gemini, about 3 minutes):

```powershell
python -m troubleshooter.answer_evaluation
```

For each question the hybrid search sends its top three sections, and the answer is judged only by its citations. The results are saved to `evaluation/answer_results.csv`, which holds codes and outcomes only, no manual text.

Results with `gemini-3.5-flash-lite`:

| What the search sent | Questions | Cited the right section | Said nothing matches | Answered from other sections |
| --- | --- | --- | --- | --- |
| Right section among the three | 20 | 20 | 0 | 0 |
| Right section not among the three | 10 | 0 | 4 | 6 |

- When the search found the right section, the answer cited it every time. No answer failed the citation check.
- When the search missed it, the LLM said nothing matched in 4 of 10 questions and answered from the closest wrong section in the other 6. Those answers still cite their sections, so the mismatch can be seen on the screen.
- Two runs gave the same outcome for every question they both covered.
- The search is the limit: it sends the right section for 20 of 30 questions. Better retrieval would raise the number of right answers more than changing the instructions to the LLM. The instructions were not tuned on these questions.

## Known limits

- **Different words for the same thing.** For "one of the I/O boards is not talking to the controller", the manual's answer is 71058, *Lost communication with I/O unit*. No method finds it: "board" never matches "unit", and the words "pendant" and "stopped" pull emergency stop messages to the top instead. The LLM now says that those sections do not match, so no wrong answer is shown, but the right section is still not found. A better embedding model or a reranker could help.
- **Every word in the description counts.** Notes or unrelated text typed into the description change the results, because keyword search scores every word. Describe only the fault.
- **Closest is not the same as correct.** Description results are the closest manual sections, not a diagnosis. Compare each one with what the machine shows before acting on it.
- **The LLM can answer from the wrong section.** When the search misses the right section, the LLM answered from the closest wrong one in 6 of 30 test questions. Its citations show which section it used, so check that section against the machine.
- **The answer needs internet.** The LLM runs on Google's servers. Without a connection, or with the online switch off, the app shows the manual results without an answer. A model that runs on the site's own hardware is planned (see [Future upgrades](#future-upgrades)).
- **Free tier terms.** On Gemini's free tier, prompts may be used by Google to improve its products, and the number of requests per day is limited. That is acceptable for public manual text and test questions. With the online switch on, the engineer's fault description is sent too, so for a plant's own fault details use a paid tier, a local model or the switch. Maintenance reports are never sent.
- **Reports stay on one laptop.** The history is a file on the laptop that saved it, so engineers on other laptops do not see each other's reports. A shared site server and sending reports to the site's maintenance system (CMMS) are planned (see [Future upgrades](#future-upgrades)).
- **The PDF uses a basic font.** It can only draw Western European characters. Common symbols such as dashes and curly quotes are swapped for plain ones, and anything else, for example Hindi or Chinese text, shows as "?". Embedding a Unicode font would fix this.
- **A report holds what the engineer enters.** The app checks that the fields are filled in, not that they are true.
- **One manual so far.** Only the ABB IRC5 troubleshooting manual, Revision K, is loaded, and the fault records cover the same controller. Questions about other equipment find nothing yet.

## Roadmap

| Version | Scope | Status |
| --- | --- | --- |
| v1 | Structured fault list, input form, case-insensitive error code search | Done |
| v2 | Read the ABB IRC5 troubleshooting manual, split it into sections tagged with manual, revision and page, and show the manual text for an error code | Done |
| v3 | Search by fault description: keyword, vector and hybrid search compared on 30 test questions, with hybrid search in the app | Done |
| v4 | LLM-written answers from the found sections with checked citations, an online switch and fallback, measured on 30 test questions | Done |
| v5 | Maintenance report with PDF download and earlier reports for the same fault, and final clean-up | Done |
| Next | See [Future upgrades](#future-upgrades) | Ideas |

## Future upgrades

- **AI answers without internet.** A model that runs on the site's own hardware (for example Qwen through Ollama), so answers work offline and fault details never leave the site. The answer code already tries a list of models in order, so a local model is one more entry after Gemini, and it can still answer with the online switch off. The 8 GB development laptop has little memory to spare, so it suits laptops with more memory or the site server below, where one machine answers for every engineer. Before engineers rely on it, it must pass the same 30 test questions as Gemini.
- **More manuals and equipment.** Each manufacturer lays out its manual differently, so each new manual needs its own section reader (FANUC, KUKA, Siemens and others), text recognition (OCR) for scanned manuals, and its own test questions, so the results are measured before engineers rely on them. A site's own procedures and checklists could be added the same way.
- **Learning from the site's own repairs.** Search the saved maintenance reports by description as well as by error code, so "how did we fix this last time?" is answered even when the controller showed no code.
- **A site server.** Run the app, and the local model, on one computer on the plant's own network, so every engineer opens it in a browser on a laptop or tablet, sees the same reports and needs no internet. This needs a login, a database in place of the report file, backups, and sending reports to the site's maintenance system (CMMS).
- **A public demo website.** A hosted copy for showing the project, with sample data only (no manufacturer manual text, which is copyrighted) and a limit on AI answers, so visitors cannot use up the free quota.
- **Better search.** A reranker or a stronger embedding model, for descriptions that use different words from the manual.
- **A Unicode font for the PDF**, so reports in any language print correctly.

## Safety note

The assistant suggests *possible* causes and checks, not confirmed diagnoses. Always verify findings against the manufacturer's documentation for the exact model and software version, and follow site safety procedures before working on any equipment. A maintenance report records what the engineer found and did; it does not replace the site's own work order and sign-off process.

## Tech stack

Python 3.14, Streamlit 1.67, pandas 3.1, NumPy 2.5, pypdf 7.4, bm25s 0.3 with PyStemmer, sentence-transformers 6.3 (`BAAI/bge-small-en-v1.5`), google-genai 3.12 (`gemini-3.5-flash-lite`), python-dotenv 1.2, fpdf2 2.9, pytest 9.2

## License

MIT, see [LICENSE](LICENSE).
