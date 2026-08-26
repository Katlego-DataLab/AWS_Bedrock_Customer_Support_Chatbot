Evaluation Observations

Summary

I ran the automated test suite (harness-tests.json, covering the bug-report, FAQ, and other-request routes) through generate-eval-dataset.py and evaluated the results with Amazon Bedrock Evaluations using LLM-as-a-judge (Builtin.Correctness, evaluated by amazon.nova-pro-v1:0).

* Initial run(s): correctness scores ranged from approximately 0.50–0.80, with the bug-report test case presenting the main area of concern.
* Final run (support-chatbot-eval-run-3): the chatbot achieved a correctness score of 0.90.

The final score indicates that the chatbot generally produced correct responses across the evaluated scenarios, while a small number of inconsistencies remained.

Issues Found

During manual testing and evaluation, two issues were identified in the bug-report and conversation-handling behaviour:

1. Incorrect “already reported” behaviour. In one test case, the chatbot responded to a new bug report by stating that the issue had already been logged and provided multiple ticket IDs. The expected behaviour was to first collect the missing required information from the customer before creating a bug report.
2. Failure to consistently enforce the bug-report information gate. The expected workflow requires the chatbot to collect the bug description, reproduction steps, and customer environment before calling create_bug_report. The evaluation showed that this workflow was not consistently followed in every scenario.

Fixes Applied

I strengthened the system_prompt.txt instructions by adding explicit rules to prevent the chatbot from:

* Claiming that a bug has already been reported, known, or investigated unless it personally called create_bug_report earlier in the same conversation and received a valid ticket ID.
* Calling create_bug_report with placeholder values such as "Not provided", "N/A", repeated questions, or other values that were not explicitly provided by the customer.
* Treating missing bug-report information as complete.
* Creating a ticket before all three required fields have been genuinely provided by the customer.

These changes were intended to improve the consistency and correctness of the bug-report workflow while preserving the existing FAQ and human-support routing behaviour.

Final Evaluation Observation

The final evaluation achieved a 0.90 correctness score, showing that the chatbot was correct in the large majority of evaluated cases.

The FAQ-based responses performed well when the requested information was directly available in the approved FAQ. The chatbot also demonstrated appropriate handling of requests outside the supported FAQ scope by directing customers to human support.

The main remaining weakness was the bug-report conversation flow. In particular, the evaluation dataset showed an instance where the chatbot reported multiple ticket IDs before collecting the required bug information from the customer. A simple greeting also resulted in the chatbot referencing information from previous requests instead of responding only to the current greeting.

Overall, the 0.90 correctness score demonstrates strong overall performance, while the remaining observations identify specific areas for further improvement, particularly enforcing the bug-report information gate and maintaining clean conversation context.