# Northwind Exception Triage Copilot: Dispatcher Quickstart Guide

## What the Copilot does
It summarizes carrier holds, cites matching SOP/customs rules, and drafts a recommended next action. It does not send customer emails, issue billing credits, or release customs holds without explicit human approval.

## Three-step shift workflow
1. **Check citations:** For high-value or customs-held shipments, open a cited SOP or tariff source and confirm it applies to this ticket before accepting the draft.
2. **Respect abstentions:** If the copilot says **"Insufficient evidence - escalate to shift lead"**, do not guess. Route the ticket through the manual SOP queue.
3. **Flag bad drafts:** Mark **Needs Heavy Edit** and select the failure tag when a draft uses an outdated rule or wrong hold code.

## Escalation
- Workflow help: contact the hub's named shift champion using the approved internal support channel.
- Urgent defect or outage: stop using the copilot for affected tickets, switch to manual triage, and notify the designated on-call owner.
- Never put customer, shipment, or personal data into an unapproved feedback channel.

## Adoption measurement definitions
- An active operator is a rostered operator with at least one qualifying event inside the cohort's declared observation window. Weekly active coverage is calculated for each complete seven-day bucket; the reported rate is the lowest weekly rate.
- Acceptance and heavy-rewrite rates use non-abstained runs as their denominator.
- Citation click rate uses only runs where citations were available.
- Events are deduplicated by event_id within the evaluated cohort; event timestamps must be timezone-aware and inside the start-inclusive, end-exclusive reporting window. The evaluator can receive records from multiple cohorts and ignores records outside the cohort being evaluated.
