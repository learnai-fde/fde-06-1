# Northwind Exception Triage Copilot: Dispatcher Quickstart Guide

## 1. What the Copilot Does (and Does Not Do)
- **What it does:** Summarizes carrier hold details, cites matching SOP/customs rules, and drafts a recommended next action.
- **What it does not do:** It never sends customer emails, issues billing credits, or releases customs holds without your explicit approval.

## 2. Three-Step Shift Workflow
1. **Check the inline citations:** Click at least one cited SOP or tariff link before accepting a draft for a high-value or customs-held shipment.
2. **Respect abstentions:** When the copilot displays **"Insufficient evidence - escalate to shift lead"**, do not guess; route the ticket using the standard manual SOP queue.
3. **Flag bad drafts in one click:** If a draft cites an outdated rule or suggests the wrong hold code, mark **Needs Heavy Edit** and pick the failure tag so engineering fixes the root source.

## 3. Escalation & Support
- **Shift Champion:** Ask your hub champion on `#northwind-triage-pilots` for workflow help.
- **Urgent Defect / Outage:** Switch to manual triage immediately and alert `@fde-oncall`.
