# TODO

## Fix thumbs up/down button styling
After a user likes or disliked a response, the selected thumb should turn filled — blue for thumbs up, red for thumbs down. Currently the icon stays as an outline and doesn't change color. See `misc/thumbs_up_down_debugging.md` for full debugging notes.

## Investigate in-process eval concurrency degradation
Running eval cases concurrently within a single process (concurrency=5) degrades LLM response quality — pass rate drops to 59-73% vs 100% at concurrency=1. The issue is **not** API-side: running 5 separate OS processes in parallel (each with concurrency=1) passes 22/22 across all 5. Something in the shared Python async event loop causes degraded responses.

**Proposed fix for eval runner:** Run each category (happy_path, adversarial, edge_case, multi_step) as a separate subprocess with concurrency=1, but launch all 4 subprocesses in parallel. Each eval set runs sequentially within its own process while all 4 sets run concurrently across isolated processes. This gives us the speed benefit of parallelism without the in-process concurrency issue.

## Fix scope violations and confidence scoring for clinical notes
The verification system (`verification.py`) was designed for medication safety reviews and doesn't account for `get_patient_clinical_notes`. Two issues:

1. **Scope violations:** `_check_scope_compliance` flags clinical note summaries as "diagnosing conditions" and "making treatment decisions" because the summary naturally describes conditions and plans from the notes. The scope checker prompt needs to allow reporting findings from clinical notes (similar to how reporting existing dosages from the patient record is already allowed).

2. **Confidence scoring:** `_compute_confidence` always penalizes when `get_patient_medications`, `get_patient_allergies`, `get_patient_conditions`, and the safety tools aren't called — even when only `get_patient_clinical_notes` was requested. The scoring logic should recognize that a clinical notes query is a valid standalone workflow that doesn't require the medication safety pipeline. Consider keying confidence factors off the tools that are actually relevant to the user's query rather than always expecting the full safety review toolset.
