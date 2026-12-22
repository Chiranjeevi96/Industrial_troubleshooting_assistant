# AI Industrial Troubleshooting Assistant

A Streamlit app that helps maintenance, robotics and automation engineers find possible causes and diagnostic checks for industrial machine faults.

> **Status:** v1 complete. The app finds known faults by exact lookup in a structured fault list. Retrieval from manufacturer manuals (RAG) and LLM-written answers come next; see the roadmap below.

## The problem

When a machine stops, the information needed to fix it is usually spread across equipment manuals, alarm lists and old maintenance records. Finding the right page takes time, especially when no experienced engineer is around.

## What v1 does

- Takes the manufacturer, equipment type, controller model (optional), error code, operating conditions (optional) and a fault description (optional)
- Lists any required field that is empty before searching
- Matches the error code against the fault list, ignoring capital letters and extra spaces
- Narrows the results by controller model when one is given
- Shows each matching fault as a card with its possible cause, what to check, the recommended action and the manual page it came from
- Says clearly when no known fault matches
- Shows the full fault list for transparency

## Knowledge base

`data/fault_records.csv` holds five faults from ABB's *Operating manual - Trouble shooting, IRC5* (document 3HAC020738-001, Revision K):

| Error code | Fault | Manual page |
| --- | --- | --- |
| 71058 | Lost communication with I/O unit | 315 |
| 20010 | Emergency stop state | 103 |
| 20252 | Motor temperature high, DRV1 | 122 |
| 50204 | Motion supervision | 290 |
| 38213 | Battery charge low | 172 |

Each record is a short summary in my own words with the page it came from, so it can be checked against the manual. The manual itself is not in this repository because it is copyrighted by ABB. It can be downloaded from [ABB's library](https://library.e.abb.com/public/e6617595547fc6c2c1257cc5004451bd/Operating%20manual_Trouble%20shooting_3HAC020738-001_revK_en.pdf) into `data/manuals/`, which Git ignores.

Every record has these columns:

| Column | Meaning |
| --- | --- |
| manufacturer | Equipment maker, e.g. ABB |
| equipment_type | e.g. Industrial Robot |
| controller_model | e.g. IRC5 (may be empty) |
| error_code | Alarm or event number shown on the controller, stored as text |
| fault_title | Name of the fault as given in the manual |
| possible_cause | What may have caused it |
| diagnostic_check | What to check first |
| recommended_action | What to do next |
| source_document | Manual and revision the record comes from |
| source_page | Page number printed in the manual |

## How it works

`app.py` only draws the screen. The logic lives in the `troubleshooter` package, so it can be tested without starting the app:

- `knowledge_base.py` reads the CSV as text, removes stray spaces and stops with a clear message if a column or required value is missing
- `search.py` checks the required inputs, normalises capital letters and spacing on both sides, and returns the matching records

```text
Industrial_troubleshooting_assistant/
├── app.py
├── troubleshooter/
│   ├── knowledge_base.py
│   └── search.py
├── data/
│   └── fault_records.csv
├── tests/
│   ├── test_knowledge_base.py
│   ├── test_search.py
│   └── test_app.py
├── pyproject.toml
└── requirements.txt
```

## Getting started

Requires Python 3.14. The commands below are for Windows PowerShell, run from the project folder. If `python --version` shows a different version, create the virtual environment with the full path to a Python 3.14 `python.exe` instead.

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
streamlit run app.py
```

The app opens in the browser at `http://localhost:8501`.

To run the tests:

```powershell
pytest -v
```

The 19 tests cover loading and checking the fault list, the search, and the screen itself through Streamlit's `AppTest`.

## Roadmap

| Version | Scope | Status |
| --- | --- | --- |
| v1 | Structured fault list, input form, case-insensitive error code search | Done |
| v2 | Load the ABB IRC5 troubleshooting manual and split it into sections tagged with manual, revision and page | Planned |
| v3 | Hybrid search: exact match on error codes plus vector search on the fault description, measured against a set of test questions | Planned |
| v4 | LLM-written answers that cite the manual page | Planned |
| v5 | Maintenance report and final clean-up | Planned |

## Safety note

The assistant suggests *possible* causes and checks, not confirmed diagnoses. Always verify findings against the manufacturer's documentation for the exact model and software version, and follow site safety procedures before working on any equipment.

## Tech stack

Python 3.14, Streamlit 1.67, pandas 3.1, pytest 9.2

## License

MIT, see [LICENSE](LICENSE).
