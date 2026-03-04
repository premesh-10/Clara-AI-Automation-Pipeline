# 🤖 Clara AI Automation Pipeline

## 📋 Executive Summary

This repository contains a zero-cost, deterministic automation pipeline designed to convert unstructured conversational transcripts from demo and onboarding calls into version-controlled, production-ready AI voice agent specifications. The system processes raw, noisy inputs from service-trade businesses (e.g., HVAC, plumbing, fire protection) and generates structured JSON definitions and Retell API-compliant agent payloads. By enforcing strict separation of state, idempotency, and missing-data constraints, the architecture eliminates hallucination risk while strictly adhering to zero cloud-spend limitations.

---

## 🏛️ Architecture Overview

The system is decomposed into three distinct execution phases, ensuring modularity and deterministic output:

* **Ingestion Layer:** Reads `.txt` audio transcripts dynamically from `data/demo_calls/` and `data/onboarding_calls/`. It supports batch execution by targeting matching glob prefixes.
* **Deterministic Rule-Based Extraction Engine (`pipeline_logic.py`):** Replaces paid LLM extraction with an edge-side, zero-cost heuristic NLP engine utilizing targeted Regex parsing. It safely handles negation detection, array deduplication, and integration constraint matching customized for service-trade verticals.
* **Pipeline A (`pipeline_a.py`):** Ingests demo transcripts, evaluates missing critical variables, and generates the immutable `v1` JSON objects representing initial agent configurations.
* **Pipeline B (`pipeline_b.py`):** Ingests onboarding transcripts, retrieves the `v1` context, and performs intelligent dictionary diffing. It merges arrays (e.g., computing set unions for new emergency triggers), resolves explicit unknowns, patches updated routing protocols, and outputs the operational `v2` payload alongside a granular Markdown changelog.
* **N8N Orchestration (`workflows/`):** A webhook logic flow export that illustrates how these Python scripts execute within an orchestrator environment cleanly, bypassing paid SaaS pipeline subscriptions.

---

## 🛡️ Deterministic State & Version Guarantees

Preserving operational data integrity is the primary design directive. The system adheres to the following constraints natively:

* **Immutability of v1:** Once generated, `v1` definitions are immutable. Scripts natively refuse to overwrite existing `/v1/` hierarchies unless passed a hard `--force` flag.
* **Derived Configurations:** `v2` payloads are derived strictly from `v1`. Unchanged and unrelated nested variables are mathematically preserved.
* **Silent Assumption Prevention:** Missing fields (such as missing timezones or empty emergency definitions) are mapped explicitly into a `questions_or_unknowns` array. The generator never hallucinates default values.
* **Diff Resolution Logging:** `pipeline_b.py` explicitly tracks exact property-level transitions in an output `changelog.md`. It also verifies and logs when explicit unknowns have been resolved by new onboarding text.
* **Non-Destructive Idempotency:** The pipelines are safe to re-run. Overwrites are halted automatically if zero new variables are detected within the onboarding diff calculation, preventing unbounded file churn.

---

## 🧹 Prompt Hygiene Compliance

The automation engine generates `agent_spec.json` outputs that conform strictly to the required conversation logic architecture. Internal tools and fallback directives are explicitly segmented.

**Business Hours Flow Inclusion:**
* Greeting statement execution.
* Interrogation of the caller's purpose.
* Mandatory collection of caller name.
* Mandatory collection of caller phone number.
* `transfer_call` tool execution to predefined office targets.
* Deterministic transfer-fail fallback logic triggered dynamically.
* Solicit "Is there anything else I can help you with today?".
* Polite closure hook.

**After Hours Flow Inclusion:**
* Alternate greeting execution explicitly denoting after-hours status.
* Interrogation of the caller's purpose.
* Confirmation against the strict array of extracted emergency triggers.
* **If Emergency:** Immediate mandatory collection of name, phone number, and *Service/Dispatch Address*. `transfer_call` tool execution to predefined dispatch targets. Deterministic transfer-fail fallback execution.
* **If Non-Emergency:** Trigger standard non-emergency routing summary protocols to confirm followup during forthcoming business hours.
* Solicit "Is there anything else?".
* Polite closure hook.

**API Tool Constraints:**
* The generated prompt contains strict `RULES` preventing the AI from referencing internal function calls or fallback systems to the caller.
* Absolute timeout latency (e.g., "Wait EXACTLY 60 seconds") is stripped from natural language prompts and correctly structured as a `timeout_ms` property embedded within the JSON `tools` array for exact Retell API compliance.

---

## 📁 Folder Structure

The repository enforces standard staging isolation between logic, ingestion, and deterministic output states:

```
├── data/
│   ├── demo_calls/          # Input directory for exploratory demo transcripts.
│   └── onboarding_calls/    # Input directory for operational refinement transcripts.
├── outputs/
│   └── accounts/
│       └── <account_id>/
│           ├── changelog.md         # Captures explicit variable deltas between stages.
│           ├── v1/
│           │   ├── account_memo.json
│           │   └── agent_spec.json
│           └── v2/
│               ├── account_memo.json
│               └── agent_spec.json
├── scripts/
│   ├── pipeline_a.py        # Demo payload generation runner.
│   ├── pipeline_b.py        # Onboarding payload generation + diffing runner.
│   └── pipeline_logic.py    # Zero-cost rule-based extraction engine.
└── workflows/
    └── n8n_workflow.json    # External webhook orchestration mock graphic.
```

---

## 🚀 How to Run Locally

### Prerequisites
* Python 3.8+ (No external `pip` dependencies required for core logic).

### Execution
The pipelines use glob matching to automatically process all target transcripts inside `/data/` per run.

1. Clone repository and navigate to the execution shell:
   ```bash
   cd ./pipeline/scripts/
   ```
2. Trigger the generation of v1 schemas based on demo transcripts:
   ```bash
   python pipeline_a.py
   ```
   *Note: If re-running over existing v1 JSONs, the process will gracefully skip to protect manual review states. To violently overwrite, run `python pipeline_a.py --force`.*

3. Trigger the ingestion of onboarding data to compute sets and generate v2 schemas:
   ```bash
   python pipeline_b.py
   ```

---

## ⚠️ Error Handling & Safety

The architecture embraces failure to prevent corruption of the production schema configuration files:

* **Atomic File Writes:** The pipeline writes initial JSON objects into ephemeral `.tmp.json` scopes in-memory. It relies on the OS-level `os.replace` operation for final placement, preventing half-written corrupted files upon abrupt pipeline termination.
* **Empty Transcript Protection:** Malformed webhook bodies or corrupted ingestion pipelines will produce zero-byte audio transcripts. A `.strip()` evaluation terminates processing and fires a logging error rather than generating default `"Unknown"` schema structures.
* **Critical Variable Validation:** If the core identifier `company_name` extraction fails across the demo phase, the script correctly determines it cannot dynamically render valid AI prompt interpolations. It logs a CRITICAL flag into `questions_or_unknowns` and willfully aborts `agent_spec.json` fabrication to prevent deploying agents to production labeled as `"UNKNOWN"`.

---

## 🛑 Known Deterministic Limitations

Operating under strictly $0 cloud limitations requires heuristic parsing tradeoffs compared to an LLM-assisted backend pipeline. Be advised of the following deterministic fail-states:

* **Semantic Rephrasing Resilience:** The heuristic regex engines search for structurally defined time blocks or key terminology. Variations in pure semantics (e.g., "We pushed our routing schedule back by two hours") are impenetrable to standard parsing and will inherit previous values silently.
* **Chained Negations:** The NLP negation pattern correctly identifies isolated non-boolean strings ("It wasn't a pipe burst"). However, recursively nested conditionals or compound chained sentences risk trapping only the prefix, occasionally producing false positive array matches.
* **Lexical Array Revocations:** The onboarding array merging relies mechanically on set-theory unions. If an onboarding agent explicitly *revokes* an emergency condition without providing a structural command mapping logic, the union will merge rather than subtract, creating hallucinated valid scopes.

These are explicitly stated deterministic boundaries resulting from adhering perfectly to the assignment's fiscal constraints.

---

## 🛣️ Production Improvement Roadmap

To advance this pipeline into high-volume production for Clara Answers, the following structural roadmap is advised:

1. **Structured LLM Interceptors:** Swap `pipeline_logic.py` with an actual JSON Structured-Output LLM model (e.g., `gpt-4o-mini`) via function calling for vastly superior semantic abstraction across unpredictable trades environments, eliminating the limitations of regex chaining. 
2. **FastAPI Wrapping:** Rather than operating via shell inputs or n8n generic execs, wrap `pipeline_a` and `pipeline_b` in high-performance `FastAPI` endpoints listening for inbound REST payloads originating structurally from ServiceTrade or a custom CRM frontend.
3. **Pydantic Validation Layer:** Install `pydantic` to enforce hard type validation upon `account_memo.json` schemas, guaranteeing that arbitrary text variables (like timeout delays) strictly evaluate to non-zero, safely bounded integers integers before they mutate the `agent_spec.json` tools array.
4. **Cloud Object Abstraction:** Replace local OS file handling routines with an S3-compatible Blob storage driver (such as AWS boto3) paired with an edge database like Supabase/PostgreSQL for querying exact version revisions of agent specs.
