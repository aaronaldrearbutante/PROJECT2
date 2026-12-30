# Submission readiness

Technical integration is reviewed. The final illustrated report dated December 6, 2026 is
[BCA182_Project2_Lab_Report_Final.pdf](BCA182_Project2_Lab_Report_Final.pdf). Member review and
the remaining course evidence packaging below are separate from repository publication. The authoritative
coverage is [final_integration_review.md](final_integration_review.md), checked against the restored
eight-page assignment. The report is [report_draft.md](report_draft.md).

## Required student actions

1. The report lists John Paul Maluya and Charles Estrada, BCA 182 / B187.1. Its submission date
   is December 6, 2026, as subsequently requested by the members. Review the
   technical discussion, conclusion and attribution and be ready to explain the implementation.
2. The final PDF's Appendix A includes reviewed, redacted December 1 board/module photographs
   and the December 5 demo screenshots. Raw originals are in `private/photos/` and must not
   be uploaded directly. The two earlier reviewed
   Grafana screenshots and numerical hardware evidence are already publication candidates;
   see [publication_evidence.md](publication_evidence.md). The report must also include the
   requested genuine build/upload/diagnostic/telemetry/command/database evidence. Saved logs
   support these, but no missing screenshot is represented as captured.
3. The destination is `https://github.com/pauul14/BCA182-Project2-IoT-Monitor`. The members
   authorized a normal push to `main` only after the direct collaborator and pending invitation
   lists can both be checked and contain no Claude Code or Anthropic accounts. Any new local
   commit needs separate approval. Repository permissions must stay unchanged. Submit through
   the instructor's announced channel by their deadline.

## Genuine limitations to retain

H2-7 fails the project's 40 ms LCD redraw target (43.657 ms maximum), while the final boot's
sensor timing passes. The assignment does not specify a 40 ms LCD limit. Preserve the result;
do not silently lower the requirement or label a host rendering test as a board timing fix.

The AHT is protocol-compatible with AHT2x but its exact marking is unknown. No microSD card or
IR remote was available; the saved no-card result and successful own-IR echo substantiate those
limits. A real alert-firing screenshot, welcome photo and LED-OFF photo are absent. Page 5's
threshold/event-or-alert minimum is covered by existing dashboard evidence, so an alert screenshot
is an open project check rather than an automatic assignment blocker.

The operator's outage-LED statement is ambiguous; serial pin transitions and automated broker
recovery passed. A new physical observation could settle that point, but was not performed here.
The unexplained post-continuity MQTT timeout and earlier USB-associated restarts remain documented.
Router-outage testing and a second-person clean-machine deployment are not claimed.

## Rebuilding and publication checks

Follow README setup and placeholder build instructions first. New credentials must be provisioned
locally; never copy the original student's private configuration or compiled image. The one-use
P2-HW1/P2-HW2 approvals are consumed on this laptop. Another upload here requires a newly reviewed
batch and backup; a historical approval is not permission to flash again.

Fresh public-source export reproduction passed 11/11 offline checks and 210 Python tests
without private configuration. The first export's genuine private-file test dependency and
the corrected retry are both preserved. Dependencies were already installed on this laptop;
first-time downloads, live services and a second person's deployment are not claimed.

Run `.venv\Scripts\python tools\audit_publication.py --history --ref main` with real local secrets available
immediately before publishing, then inspect `git status --short` and the actual staged file list.
The scan cannot inspect photograph pixels or identify all unknown secrets, so only reviewed
images belong in `docs/images/`. The course PDF, raw serial logs, firmware/backups, raw photos,
private settings, downloaded services and agent-specific configuration remain excluded.
