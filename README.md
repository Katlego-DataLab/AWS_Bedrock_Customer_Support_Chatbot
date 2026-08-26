# AWS Bedrock Customer Support Chatbot (AgentCore Edition)

![Udacity](https://img.shields.io/badge/Udacity-AWS%20AI%20%26%20ML%20Engineer-blue) ![AWS](https://img.shields.io/badge/AWS-Bedrock%20AgentCore-orange) ![Python](https://img.shields.io/badge/Python-3.12-green) ![License](https://img.shields.io/badge/License-MIT-lightgrey)

A customer support chatbot for a fictional online shop, built on **Amazon Bedrock AgentCore** (Harness + Gateway). It classifies incoming customer messages and routes them appropriately: bug reports are collected and turned into DynamoDB tickets through a Lambda-backed Gateway tool, platform questions are answered from an embedded FAQ, and everything else is redirected to human support.

This is a capstone project for Udacity's **AWS AI & ML Engineer Nanodegree (nd905)** *Customer Support Chatbot with Amazon Bedrock AgentCore*.

---

## Overview

The chatbot handles three categories of customer message:

- **Bug reports** — collects a description, steps to reproduce, and environment details, then calls a Gateway-exposed Lambda tool (`create_bug_report`) to persist a ticket in DynamoDB.
- **Platform questions** — answered directly from `online_shop_faq.md` (orders, shipping, returns, payments, account, privacy), grounded in the FAQ rather than guessed.
- **Everything else** — politely redirected to human support.

## Architecture

The bot runs as a Bedrock AgentCore **Harness** (model: `amazon.nova-pro-v1:0`), configured with a `system_prompt.txt` that governs classification, FAQ answering, and critically  when it is and isn't allowed to file a bug ticket. The Harness is wired to an AgentCore **Gateway**, which exposes the bug-report Lambda as a callable tool (`bugreports___create_bug_report`). The Lambda validates that `description`, `stepsToReproduce`, and `environment` are all present before writing to DynamoDB, and returns an error back to the model (rather than filing an incomplete ticket) if any field is missing.

Two IAM roles support this: a `GatewayRole` for the Gateway itself and a `HarnessExecutionRole` for the Harness, both provisioned via CloudFormation alongside the Lambda and DynamoDB table.

## Tech Stack

Amazon Bedrock AgentCore (Harness + Gateway) · AWS Lambda · Amazon DynamoDB · AWS CloudFormation · boto3 · Python 3.12 · Amazon Bedrock Evaluations · amazon.nova-pro-v1:0

- **Amazon Bedrock AgentCore Harness** — hosts the conversational agent and system prompt
- **Amazon Bedrock AgentCore Gateway** — exposes `create_bug_report` as a tool the model can call
- **AWS Lambda** (`create_bug_report`) — validates input and persists tickets
- **Amazon DynamoDB** (`BugReports` table) — ticket store, keyed on `ticketId`
- **Amazon Bedrock Evaluations** — LLM-as-a-judge automated correctness scoring
- **AWS CloudFormation** — infrastructure as code for both the tool stack and the eval/testing stack

## Key Features

- Prompt-enforced classification with strict routing rules for bug / question / other
- Bug reports handled via a real Gateway tool call, not a hardcoded branch
- An explicit **information gate**: the model is instructed not to call `create_bug_report` with placeholder values ("Not provided", "N/A", etc.) and not to claim a bug was "already reported" unless it personally created a ticket earlier in the same conversation
- FAQ answers grounded strictly in `online_shop_faq.md` — no hallucinated policy answers
- Automated test suite (`harness-tests.json`) covering FAQ (covered + uncovered), bug reports, redirects, and ambiguous greetings
- One-command dataset generation + Bedrock Evaluations job creation (`generate-eval-dataset.py`, `create_eval.sh`)

## Setup & Deployment

### Prerequisites
- An AWS account with Amazon Bedrock access enabled, in `us-east-1`
- AWS CLI configured with credentials that can deploy CloudFormation stacks
- Python 3.12+ and pip

### 1. Install dependencies
```bash
pip install -r requirements-dev.txt
```

### 2. Deploy the bug-report tool stack
```bash
aws cloudformation deploy \
  --template-file cloudformation-tool.yaml \
  --stack-name bug-report-tool-stack \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1
```
This creates the `BugReports` DynamoDB table, the `create_bug_report` Lambda function, the `GatewayRole`, and the `HarnessExecutionRole`.

### 3. Deploy the evaluation/testing stack
```bash
aws cloudformation deploy \
  --template-file cloudformation-testing.yaml \
  --stack-name bug-report-testing-stack \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1
```
This creates the S3 bucket (`udacity-agentic-engineer-c1-eval-<account-id>`) and the `bedrock-eval-role` IAM role used by the evaluation job.

### 4. Stand up the Gateway and Harness
```bash
python create_harness.py
```
Creates the AgentCore Gateway target pointing at the `create_bug_report` Lambda, and the Harness itself, loading `system_prompt.txt` as the system prompt and registering the Gateway tool.

### 5. Smoke-test in the Harness playground
Open the AgentCore Harness playground in the console and run a few manual conversations FAQ questions, a bug report, an off-topic request before running the full automated suite.

## Testing Instructions

### Automated test suite
`harness-tests.json` defines the test cases (FAQ covered, FAQ uncovered, other-request redirect, ambiguous greeting, bug-report information-gate check).

Generate the evaluation dataset by running the Harness against every test case:
```bash
./create_eval.sh
```
which wraps:
```bash
python generate-eval-dataset.py \
  --tests-json harness-tests.json \
  --harness-id support_chatbot \
  --out-jsonl output_eval_dataset.jsonl
```

Upload the dataset and kick off a Bedrock Evaluations job:
```bash
./upload.sh

aws bedrock create-evaluation-job \
  --job-name support-chatbot-eval-run-3 \
  --role-arn arn:aws:iam::<account-id>:role/bedrock-eval-role \
  --evaluation-config '{
    "automated": {
      "datasetMetricConfigs": [{
        "taskType": "General",
        "dataset": {
          "name": "support-chatbot-eval-dataset",
          "datasetLocation": {
            "s3Uri": "s3://udacity-agentic-engineer-c1-eval-<account-id>/output_eval_dataset.jsonl"
          }
        },
        "metricNames": ["Builtin.Correctness"]
      }],
      "evaluatorModelConfig": {
        "bedrockEvaluatorModels": [{
          "modelIdentifier": "amazon.nova-pro-v1:0"
        }]
      }
    }
  }' \
  --inference-config '{
    "models": [{
      "precomputedInferenceSource": {
        "inferenceSourceIdentifier": "my-support-chatbot"
      }
    }]
  }' \
  --output-data-config '{"s3Uri": "s3://udacity-agentic-engineer-c1-eval-<account-id>/results/"}' \
  --region us-east-1
```

Once the job completes in the console, record the scores and qualitative findings — see [Evaluation Observations](#evaluation-observations) below.

## Screenshots

Evidence screenshots referenced in this project:

| Description | File |
|---|---|
| Bug-report tool CloudFormation stack | `Bug_report_stack.png` |
| Lambda function (`create-bug-report`) | `Lambda_function.png` |
| Gateway tool call in the Harness playground | `Tool_Call.png` |
| Bug report — customer conversation | `bug_report.png` |
| DynamoDB tables overview | `DynamoDB_3Tables.png` |
| DynamoDB table management view | `DynamoDB_managenment.png` |
| DynamoDB ticket item (JSON) | `DynamoDB_table_code.png` |
| DynamoDB ticket item (real data) | `DynamoDB_08_real_.png` |
| FAQ coverage — evidence 1–3 | `FAQ_EVidence_Screenshot_01.png`, `FAQ_Evidence_Screenshot_02.png`, `FAQ_Evidence_Screenshot_03.png` |
| Support chatbot evaluation job | `SupportChatBot_Eval.png` |
| Evaluation results summary | `Evaluation_results.png` |
| Correctness metric — 0.90 | `Correctness_evaluation_score_of_0_90.png`, `EvalCorrectness.png` |
| Correctness score distribution graph | `EvalGraph.png`, `Evaluatiom_Metric_0_90_graph.png` |

## Evaluation Observations

**Summary**

I ran the automated test suite (`harness-tests.json`, covering the bug-report, FAQ, and other-request routes) through `generate-eval-dataset.py` and evaluated the results with Amazon Bedrock Evaluations using LLM-as-a-judge (`Builtin.Correctness`, evaluated by `amazon.nova-pro-v1:0`).

- Initial run(s): correctness scores ranged from approximately **0.50–0.80**, with the bug-report test case presenting the main area of concern.
- Final run (`support-chatbot-eval-run-3`): the chatbot achieved a correctness score of **0.90**.

The final score indicates that the chatbot generally produced correct responses across the evaluated scenarios, while a small number of inconsistencies remained.

**Issues Found**

During manual testing and evaluation, two issues were identified in the bug-report and conversation-handling behaviour:

1. **Incorrect "already reported" behaviour.** In one test case, the chatbot responded to a new bug report by stating that the issue had already been logged and provided multiple ticket IDs. The expected behaviour was to first collect the missing required information from the customer before creating a bug report.
2. **Failure to consistently enforce the bug-report information gate.** The expected workflow requires the chatbot to collect the bug description, reproduction steps, and customer environment before calling `create_bug_report`. The evaluation showed that this workflow was not consistently followed in every scenario.

**Fixes Applied**

I strengthened the `system_prompt.txt` instructions by adding explicit rules preventing the chatbot from:

- Claiming a bug has already been reported, known, or investigated unless it personally called `create_bug_report` earlier in the same conversation and received a valid ticket ID.
- Calling `create_bug_report` with placeholder values such as "Not provided", "N/A", repeated questions, or other values not explicitly provided by the customer.
- Treating missing bug-report information as complete.
- Creating a ticket before all three required fields have been genuinely provided by the customer.

These changes were intended to improve the consistency and correctness of the bug-report workflow while preserving the existing FAQ and human-support routing behaviour.

**Final Observation**

The final evaluation achieved a **0.90 correctness score**, showing the chatbot was correct in the large majority of evaluated cases. FAQ-based responses performed well when the requested information was directly available in `online_shop_faq.md`, and the chatbot appropriately redirected requests outside the FAQ's scope to human support.

The main remaining weakness was the bug-report conversation flow one evaluation case still showed the chatbot referencing multiple ticket IDs before collecting the required bug information, and a plain greeting occasionally pulled in context from a previous request rather than responding cleanly. These are documented here as areas for further improvement rather than treated as resolved.

## Testing

```bash
cd tests
python -m pytest -v
```
Covers the ticket-creation Lambda and the evaluation-job/dataset-generation scripts' request-building logic, against mocked AWS clients.

## License & Acknowledgments

Licensed under the MIT License.

Built with 🤍 by Katlego Mathebula, with Amazon Bedrock AgentCore (Harness & Gateway), AWS Lambda, and Amazon DynamoDB, as part of Udacity's AWS AI & ML Engineer Nanodegree.
