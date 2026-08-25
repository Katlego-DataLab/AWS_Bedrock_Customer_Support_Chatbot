# Evaluation Observations

## Summary

I ran the automated test suite (`harness-tests.json`, covering the bug-report, FAQ, and
other-request routes) through `generate-eval-dataset.py` and evaluated the results with
Amazon Bedrock Evaluations using LLM-as-a-judge (`Builtin.Correctness`, evaluated by
`amazon.nova-pro-v1:0`).

- **Initial run(s):** correctness score around **0.50–0.80**, with the bug-report test
  case scoring lowest.
- **Final run (`support-chatbot-eval-run-3`):** correctness score of **[FILL IN SCORE
  FROM RESULTS PAGE]**, after the prompt fixes described below.

## Issues Found

While manually testing the chatbot with `chat.py`, I found two problems in the bug-report
route that the automated eval also picked up on:

1. **Hallucinated "already reported" responses.** On a customer's very first message
   describing a bug, the model sometimes replied that the issue "has already been reported
   and is being investigated" — without ever calling `create_bug_report` and without any
   real ticket existing. This violated the intent of the workflow (collect all three fields
   before responding definitively) even though it didn't technically violate the letter of
   the "don't invent ticket IDs" rule.

2. **Placeholder values passed to the tool.** In a couple of cases, `create_bug_report` was
   called with a field value of `"Not provided"` or with the bot's own follow-up question
   repeated back as the answer, instead of waiting for the customer to actually answer. This
   produced real DynamoDB tickets with incomplete/garbage data in the `environment` field.

## Fixes Applied

I added two new rules to the GLOBAL CONSTRAINTS section of `system_prompt.txt`:

- A rule stating the model must never claim a bug is "already reported," "already known,"
  or "already being investigated" unless it personally called `create_bug_report` earlier
  in that same conversation and received the ticket ID as a tool result.
- A rule stating the model must never call `create_bug_report` with a placeholder value
  (e.g. "Not provided," a repeated question, an empty-feeling string) — if a field isn't a
  real customer-provided answer, treat it as still missing and return to the collection step.

After re-running `create_harness.py` and manually retesting, the bug-report route correctly
asked one follow-up question at a time and only called the tool once all three fields were
genuinely provided by the customer.

## Remaining Observations

- FAQ-covered and FAQ-uncovered routing worked correctly and consistently across all test
  runs — no changes were needed there.
- The other-request (human hand-off) route also worked correctly and consistently.
- [Add any other patterns you notice in the final run-3 per-record breakdown, e.g. whether
  any specific test case still scores lower than the rest.]