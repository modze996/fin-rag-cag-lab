# Second-model review of 20 sampled answers

Date: 2026-12-16. Reviewer: Codex (a different model family from the answer model `haiku` and the judge `sonnet`), run read-only without tools.
Sample: the 20 cases of the run of 2026-12-15, repetition 0, picked to cover CAG answers the judge rated below "supported", retrieval failures and a few controls (not a random sample).
Each case was reviewed blind: Codex saw the question, the answer, the full text of the cited articles and the gold articles (each cut at 3,500 characters), but not the pipeline name or the judge verdict.
It answered three things: is the answer correct against the sources, is each claim backed by the article it cites, and do the gold articles fit the question.
This is not a human verification. The gold answers stay `checked`.

| # | question id | pipeline | gold cited | Codex: answer correct | Codex: claims supported | Sonnet judge |
|---|---|---|---|---|---|---|
| 1 | `psd2-sca-para` | cag | True | yes | partial | partial |
| 2 | `multi-testing-dora` | cag | True | yes | partial | partial |
| 3 | `multi-risk-dora-psd2` | cag | True | partial | partial | partial |
| 4 | `psd2-aisp-para` | cag | True | partial | partial | partial |
| 5 | `psd2-sca` | cag | True | partial | partial | partial |
| 6 | `dora-contract-provisions` | cag | True | partial | partial | partial |
| 7 | `psd2-execution-time` | cag | True | yes | partial | unsupported |
| 8 | `psd2-refund-payee-para` | hybrid | False | no | partial | supported |
| 9 | `psd2-refund-unauthorised-para` | hybrid | False | no | no | unsupported |
| 10 | `dora-management-body-para` | hybrid | False | no | no | unsupported |
| 11 | `psd2-notification-13m-para` | rag | False | no | partial | supported |
| 12 | `dora-register-para` | rag | False | no | no | unsupported |
| 13 | `multi-sca-liability` | cag | True | yes | yes | supported |
| 14 | `multi-unauthorised-refund-liability` | cagrag | True | partial | partial | partial |
| 15 | `psd2-incident-reporting-para` | cagrag | False | no | no | unsupported |
| 16 | `psd2-surcharging-para` | cagrag | False | no | yes | unsupported |
| 17 | `none-alpaca-fees` | cag | - | yes | yes | - |
| 18 | `none-euribor` | hybrid | - | yes | yes | - |
| 19 | `psd2-security-risk` | hybrid | True | yes | yes | supported |
| 20 | `dora-subject` | hybrid | True | partial | yes | supported |

## What it shows

- **Gold assignment:** Codex judged the gold articles to fit the question in all 18 answerable cases.
- **Gold cited vs correct answer:** in all 11 cases where the answer cited a gold article, Codex rated it correct or partly correct, never wrong. In all 7 cases where it did not, Codex rated the answer wrong. The simple `gold hit` metric therefore agrees with an independent reader on this sample.
- **Sonnet judge:** it disagreed with Codex on 4 of the 18 judged cases. In two of them (`psd2-refund-payee-para`, `psd2-notification-13m-para`) Sonnet said "supported" for an answer that cites a related but wrong article. In one (`psd2-execution-time`) it said "unsupported" for an answer Codex rated correct apart from a paragraph number. So the judge is neither systematically too strict nor too lenient; it is noisy.
- **CAG answers are not as clean as `gold hit` suggests.** Codex found wrong paragraph or article numbers in several of them (for example Art. 82(1) instead of 82(2), an Art. 98 cited that is not the source of the claim, Art. 4 references misnumbered). The right article is cited, but some details sit under the wrong reference. `gold hit` does not see that; a per-claim citation check would.
- **Limits of this review:** 20 cases, one reviewing model, excerpts cut at 3,500 characters (some "cannot be verified from the excerpt" remarks come from the cut, not from the answer), and a sample that is skewed on purpose.
