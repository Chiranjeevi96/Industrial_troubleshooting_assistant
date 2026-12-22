# AI Industrial Troubleshooting Assistant

A Streamlit app to help maintenance, robotics and automation engineers find possible causes and diagnostic checks for industrial machine faults.

> **Status:** just started. This README describes what the project is building and will be updated as each version is completed.

## The problem

When a machine stops, the information needed to fix it is usually spread across equipment manuals, alarm lists and old maintenance records. Finding the right page takes time, especially when no experienced engineer is around.

## What it will do

An engineer enters:

- manufacturer, equipment type and controller model
- the error code or alarm
- a description of the fault and the operating conditions

The app returns:

- possible causes
- diagnostic checks to carry out
- the relevant section of the manufacturer's manual, with a page reference
- a maintenance report of the fault and the checks done

## How it will work

Error codes are matched exactly against a structured fault list. The fault description is matched by meaning against sections of the manufacturer's troubleshooting manual (retrieval-augmented generation, RAG). An LLM then writes the answer using only what was retrieved, cites the manual page, and says so when nothing relevant is found.

The first manual used is ABB's IRC5 troubleshooting manual. Manuals are not stored in this repository.

## Roadmap

| Version | Scope | Status |
| --- | --- | --- |
| v1 | Structured fault list, input form, case-insensitive error code search | In progress |
| v2 | Load the ABB IRC5 troubleshooting manual and split it into sections tagged with manual, revision and page | Planned |
| v3 | Hybrid search: exact match on error codes plus vector search on the fault description, measured against a set of test questions | Planned |
| v4 | LLM-written answers that cite the manual page | Planned |
| v5 | Maintenance report and final clean-up | Planned |

## Safety note

The assistant suggests *possible* causes and checks, not confirmed diagnoses. Always verify findings against the manufacturer's documentation for the exact model and software version, and follow site safety procedures before working on any equipment.

## Tech stack

Python 3.12, Streamlit, pandas, pytest. Libraries for embeddings, vector search and the LLM will be added in later versions.
