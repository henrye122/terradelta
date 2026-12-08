# Authorship and verification

The project specification was supplied by the user. The repository implementation, numerical algorithms in Python and C++, bindings, tests, sample configuration, dashboard, documentation and synthetic experiment were generated with OpenAI Codex assistance. Codex executed the verification steps recorded in [the build record](verification/README.md). The historical case selection is a documented recipe; its optical data and accuracy remain unverified.

No independent student implementation, commit, real-event evaluation or personal verification is documented at delivery. Before using the project in an application, reproduce the results you intend to discuss and record what you actually changed. Describe the work with its author and scope. For example, after you personally complete the indicated work, a statement such as “I independently tested how connectivity changes flood region counts in an AI-assisted remote-sensing project” can be supported by your test and commit.

## Contribution record

Add one entry per contribution with the date, contributor, assistance used, problem addressed, files/commit, command executed, observed result and any remaining uncertainty. Keep verification separate from authorship. A successful local build is a verification contribution. A student-written algorithm or experiment is an implementation or experimental contribution.

## Two-to-three minute demo outline

| Time | What to show |
|---|---|
| 0:00–0:25 | State the environmental question and identify the synthetic fixture and its independently drawn flood rectangle. Disclose AI assistance and your own contributions. |
| 0:25–0:55 | Run the demo and open the before/after views. Point out persistent water, expansion and the invalid corner. |
| 0:55–1:25 | Explain one pixel's MNDWI crossing, its minimum increase and the isolated speck. Show how changing minimum size changes its class. |
| 1:25–2:00 | Open components.csv and report.json. Multiply the pixel count by pixel area. Compare filtered and raw confusion counts. |
| 2:00–2:35 | Show the tests you personally ran and measured performance. Explain a real-data limit and the next evidence needed for EMSR664. |

Only demonstrate successful runs from your own environment and clearly label any pending benchmark or case-study work.
