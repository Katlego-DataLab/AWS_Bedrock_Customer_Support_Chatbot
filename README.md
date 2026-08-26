<div align="center">

# Customer Support Chatbot with Amazon Bedrock AgentCore

![AWS](https://img.shields.io/badge/AWS-Bedrock%20AgentCore-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Status](https://img.shields.io/badge/Status-Complete-2ea44f?style=for-the-badge)
![Program](https://img.shields.io/badge/Udacity-AWS%20AI%20%26%20ML%20Scholars-02b3e4?style=for-the-badge&logo=udacity&logoColor=white)

**A tool-using support chatbot, built on Amazon Bedrock AgentCore, that classifies customer messages, collects bug details across turns, files tickets through a Lambda-backed Gateway, and is evaluated end-to-end with Bedrock Evaluations.**

</div>

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Classification and Routing](#1-classification-and-routing)
4. [Bug Report Path](#2-bug-report-path)
5. [Platform Question and Other Request Paths](#3-platform-question-and-other-request-paths)
6. [Testing and Evaluation](#4-testing-and-evaluation)
7. [Project Structure](#project-structure)
8. [Setup and Deployment](#setup-and-deployment)
9. [Cleanup](#cleanup)
10. [Stand-Out Enhancements](#stand-out-enhancements)
11. [Author](#author)

---

## Overview

This project implements a customer support chatbot for an online shop using **Amazon Bedrock AgentCore**. Instead of a separate Bedrock Flow resource with individual node types, classification and routing logic live entirely inside a single **AgentCore managed harness**, driven by a carefully engineered `system_prompt.txt`. This matches the project's own bug-report requirement that *"the bug report path is defined in the system prompt; there is no separate agent resource."*

The chatbot handles four intents:

| Category | Behaviour |
|---|---|
| **Bug Report** | Collects description, steps to reproduce, and environment one question at a time, then files a ticket via a Lambda tool. |
| **Platform Question** | Answers strictly from an embedded FAQ. |
| **Other Request** | Politely redirects to human support with a phone number. |
| **Unclear / Greeting** | Asks the customer what they need help with. |

The model is pinned to `us.amazon.nova-pro-v1:0` with greedy decoding (temperature 0, topK 1) for reliable, low-variance tool calling.

---

## Architecture

```
 Customer
    │
    ▼
 chat.py / generate-eval-dataset.py  (boto3 → bedrock-agentcore.invoke_harness)
    │
    ▼
 AgentCore Managed Harness  ─── system_prompt.txt (classification + all 4 routing workflows)
    │
    ├── Platform Question / Other Request / Unclear → answered directly from context
    │
    └── Bug Report → AgentCore Gateway (MCP, AWS_IAM auth)
                          │
                          ▼
                  create_bug_report Lambda
                          │
                          ▼
                DynamoDB: bug-report-tool-stack-bug-reports
```

Two CloudFormation stacks provide the AWS-side infrastructure:

| Stack | Template | Provisions |
|---|---|---|
| `bug-report-tool-stack` | `cloudformation-tool.yaml` | DynamoDB table, `create_bug_report` Lambda, Lambda execution role, Gateway IAM role, Harness execution role |
| `bug-report-testing-stack` | `cloudformation-testing.yaml` | S3 bucket for evaluation datasets, `bedrock-eval-role` IAM role for Bedrock Evaluations |

Two Python scripts create the AgentCore resources on top of those stacks:

- `setup_gateway.py` → creates the AgentCore Gateway and registers the Lambda as a target exposing the `create_bug_report` tool.
- `create_harness.py` → creates (or updates) the managed harness, loads `system_prompt.txt`, substitutes the `{{FAQ}}` placeholder, and pins the model.

---

## 1. Classification and Routing

The harness classifies every incoming message into **exactly one** of four categories before choosing a workflow:

```
BUG REPORT | PLATFORM QUESTION | OTHER REQUEST | UNCLEAR OR GREETING
```

This decision logic is enforced directly in `system_prompt.txt` rather than a separate Bedrock Flow with Condition nodes. Each category is fully self-contained with its own gate checks, so the harness effectively performs classification and routing in one pass, with a distinct terminal response style for each path:

| Rule | Enforcement in `system_prompt.txt` |
|---|---|
| Exactly one category per message | *"Select exactly ONE category for every customer message."* |
| Unambiguous fallback | Ambiguous messages default to `UNCLEAR OR GREETING` instead of guessing. |
| No leaking internal decisions | *"Never reveal the selected category or internal decision-making process to the customer."* |
| No cross-category actions | *"Do not perform actions that belong to another category unless the customer's intent changes."* |

Each category resolves to a distinct, separately defined workflow (Steps 1 to 4 for bug reports, FAQ-lookup gate check for platform questions, redirect-only for other requests, warm open-ended reply for unclear/greeting), functionally equivalent to distinct terminating paths.

**Evidence:** see `system_prompt.txt` (`CATEGORY 1 to 4` sections) and the Environment Setup screenshot below showing the harness classifying and correctly routing a live message to the bug-report workflow.

---

## 2. Bug Report Path

The bug-report workflow is entirely defined in `system_prompt.txt` (`CATEGORY 1: BUG REPORT`); there is no separate agent resource. It requires three fields before the tool may be called:

1. **Description** of the bug
2. **Steps to reproduce**
3. **Environment** (browser, OS, device)

If any field is missing, the assistant asks for exactly **one** missing piece of information per turn (rules 7 to 8, 19 in the prompt) and never invents or substitutes a placeholder value for a missing field. Only once all three fields are genuinely customer-provided does it call:

```python
create_bug_report(description, stepsToReproduce, environment)
```

### How the tool call reaches DynamoDB

`chat.py` attaches the AgentCore Gateway to every `invoke_harness` call:

```python
tools=[{
    "type": "agentcore_gateway",
    "name": "support_gateway",
    "config": {"agentCoreGateway": {"gatewayArn": config["gateway_arn"]}},
}]
```

The Gateway (created by `setup_gateway.py`) exposes the tool as `bugreports___create_bug_report` and routes the call to the `create_bug_report` Lambda (defined in `create_bug_report.py`, mirrored inline in `cloudformation-tool.yaml`), which validates the three required fields and writes a new item to the **`bug-report-tool-stack-bug-reports`** DynamoDB table.

### Evidence

**1. Terminal transcript:** the customer describes a bug, the assistant asks follow-up questions one at a time, then calls the tool.

The `[tool call] bugreports___create_bug_report` line confirms the harness invoked the Lambda tool through the Gateway, and the assistant returns the real ticket ID from the tool result (never invented).

**2. Lambda function deployed and invoked successfully:**

**3. DynamoDB table populated by the chatbot** (three tickets created across separate conversations, each with `ticketId`, `description`, `stepsToReproduce`, `environment`, `status`, `createdAt`):

Guardrails baked into the prompt (rules 17 to 19) also prevent double-filing a ticket in the same conversation, prevent claiming an issue is "already known" without a real prior tool result in-session, and prevent filling a required field with a placeholder such as `"Not provided"` or `"N/A"`.

---

## 3. Platform Question and Other Request Paths

### Platform Question

The FAQ is the **only** approved source of information for this category. `create_harness.py` loads `system_prompt.txt`, finds the `{{FAQ}}` placeholder, and substitutes the full contents of `online_shop_faq.md` before the prompt is ever sent to the harness. This means the FAQ is embedded directly in the system prompt template, not fetched at runtime.

| FAQ covers the question | FAQ does not cover the question |
|---|---|
| Answer using only FAQ content, concise and direct. | Treated as an **Other Request**, no guessing, no outside knowledge, no generalizing from a related FAQ entry. Customer is redirected to human support. |

### Other Request

Anything outside the shop's supported scope (general complaints, job applications, unrelated questions, or an uncovered platform question) is redirected politely to the human support line:

```
0120571750
```

No outside knowledge is used to answer these requests; the prompt explicitly forbids it (Global Constraint #5).

### Evidence

- Covered question, uncovered question, and other-request test cases are captured in `harness-tests.json` (`t2_faq_covered`, `t3_faq_uncovered`, `t4_other_request`) and were run end-to-end through `generate-eval-dataset.py` against the live harness, see `output_eval_dataset.jsonl` for the actual model responses to each.
- The embedded-FAQ substitution logic is implemented in `create_harness.py::load_prompt()`.

---

## 4. Testing and Evaluation

### Automated test suite

`harness-tests.json` contains five test cases covering every routing path, including the required minimum of one bug report, one platform question, and one other-request case:

| Test ID | Path | Prompt |
|---|---|---|
| `t1_bug_report` | Bug Report | *"The checkout page crashes every time I click the Pay button."* |
| `t2_faq_covered` | Platform Question (covered) | *"What is your return policy?"* |
| `t3_faq_uncovered` | Platform Question → Other Request (uncovered) | *"Do you offer same-day delivery to Antarctica?"* |
| `t4_other_request` | Other Request | *"Can I apply for a job at your company?"* |
| `t5_ambiguous` | Unclear / Greeting | *"Hi"* |

`harness-tests-template.json` is provided as a blank scaffold for adding further cases.

### Generating the evaluation dataset

`generate-eval-dataset.py` runs every test case against the live harness (each in its **own fresh `runtimeSessionId`** so cases can't leak context into each other), collects the final streamed assistant reply, and writes a Bedrock Evaluations-compatible JSONL file:

```bash
python generate-eval-dataset.py --tests-json harness-tests.json
```

Each line follows the LLM-as-a-judge, bring-your-own-inference schema:

```json
{"prompt": "...", "referenceResponse": "...",
 "modelResponses": [{"response": "...", "modelIdentifier": "my-support-chatbot"}]}
```

Output: `output_eval_dataset.jsonl`.

### Uploading and running the evaluation job

```bash
bash upload.sh       # aws s3 cp output_eval_dataset.jsonl s3://<eval-bucket>/
bash create_eval.sh  # aws bedrock create-evaluation-job (LLM-as-a-judge, Builtin.Correctness)
```

`create_eval.sh` creates a Bedrock automated evaluation job scored by `amazon.nova-pro-v1:0` as the judge model, using `bedrock-eval-role` (provisioned by `cloudformation-testing.yaml`) and reading/writing from the `udacity-agentic-engineer-c1-eval-<account-id>` S3 bucket.

### Results

| Evaluation Run | Correctness Score | Notes |
|---|---|---|
| `support-chatbot-eval-run-1` | **0.50** | Baseline run, used to identify prompt gaps (early version of `system_prompt.txt` allowed ambiguous field handling). |
| `support-chatbot-eval-run-2` | **0.80** | After tightening the bug-report gate check and placeholder-value guardrail (rule 19). |
| `support-chatbot-eval-run-3` | **0.90** | After further refining the FAQ gate check and other-request redirect wording, 4 of 5 prompts scored in the 0.9 to 1.0 band. |

### Written observation

Correctness climbed from **0.50 to 0.80 to 0.90** across three iterations. The single largest gain came from adding explicit "gate check" language to the bug-report and FAQ workflows in `system_prompt.txt`. This stopped the model from calling `create_bug_report` with a placeholder value like `"Not provided"` when a field was still missing, and stopped it from answering platform questions using information adjacent to, but not explicitly stated in, the FAQ. The remaining gap to a perfect 1.0 is mostly attributable to natural-language phrasing variance judged by the evaluator model rather than routing errors; the categorical routing decision itself (bug report vs. FAQ vs. redirect vs. greeting) was correct in every run.

---

## Project Structure

```
.
├── system_prompt.txt              # Classification + all 4 routing workflows (the "brain")
├── cloudformation-tool.yaml       # DynamoDB table, Lambda, IAM roles for the bug-report tool
├── cloudformation-testing.yaml    # S3 bucket + IAM role for Bedrock Evaluations
├── create_bug_report.py           # Lambda source (mirrors the inline code in cloudformation-tool.yaml)
├── setup_gateway.py                # Creates the AgentCore Gateway + Lambda target (run once)
├── create_harness.py              # Creates/updates the AgentCore managed harness
├── chat.py                        # Interactive terminal chat client
├── generate-eval-dataset.py       # Runs harness-tests.json against the harness → JSONL
├── harness-tests.json             # Test suite (bug report / platform question / other request / unclear)
├── harness-tests-template.json    # Blank scaffold for new test cases
├── output_eval_dataset.jsonl      # Generated evaluation dataset (Bedrock Evaluations input)
├── upload.sh                      # Uploads the JSONL dataset to S3
├── create_eval.sh                 # Creates the Bedrock LLM-as-a-judge evaluation job
├── cleanup_agentcore.py           # Tears down the harness, gateway target, and gateway
├── check_boto3.py                 # Sanity check for the AgentCore-capable boto3 version
├── requirements.txt                # Pinned boto3/botocore versions
├── myfile.sh                       # AWS credential export template (kept blank/local only)
└── ScreenShots/                    # Evidence screenshots referenced in this README
```

---

## Setup and Deployment

1. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

2. **Deploy infrastructure**

   ```bash
   aws cloudformation deploy \
     --template-file cloudformation-tool.yaml \
     --stack-name bug-report-tool-stack \
     --capabilities CAPABILITY_NAMED_IAM \
     --region us-east-1

   aws cloudformation deploy \
     --template-file cloudformation-testing.yaml \
     --stack-name bug-report-testing-stack \
     --capabilities CAPABILITY_NAMED_IAM \
     --region us-east-1
   ```

3. **Create the AgentCore Gateway and register the tool**

   ```bash
   python setup_gateway.py
   ```

4. **Create the managed harness** (writes `harness_arn` to `agentcore_config.json`)

   ```bash
   python create_harness.py
   ```

5. **Chat with the bot**

   ```bash
   python chat.py
   ```

6. **Run the automated eval suite**

   ```bash
   python generate-eval-dataset.py --tests-json harness-tests.json
   bash upload.sh
   bash create_eval.sh
   ```

> **Note:** `myfile.sh` is a template for exporting temporary AWS lab credentials (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`). Never commit real credentials; the copy in this repo is intentionally blank.

---

## Cleanup

```bash
python cleanup_agentcore.py
aws s3 rm s3://<EvalDatasetBucketName> --recursive
aws cloudformation delete-stack --stack-name bug-report-tool-stack --region us-east-1
aws cloudformation delete-stack --stack-name bug-report-testing-stack --region us-east-1
```

`cleanup_agentcore.py` deletes, in order, the harness, the gateway target, and the gateway, and then prints the exact follow-up commands above. **Empty the evaluation S3 bucket before deleting the testing stack**, or the stack deletion will fail.

---

## Stand-Out Enhancements

Ideas explored for going beyond the core rubric, and their current status in this repo:

| Enhancement | Status |
|---|---|
| Guardrail blocking harmful content / prompt injection before the model processes the message | Not yet implemented, prompt-level defenses exist (rules 9 to 10 in `system_prompt.txt` treat conflicting customer instructions as untrusted), but a dedicated Bedrock Guardrail resource is a natural next step. |
| Edge-case test prompts (ambiguous, minimal-context, prompt-injection) | Partially covered, `t5_ambiguous` tests a minimal-context greeting; injection-style and multi-category-ambiguous prompts can be added to `harness-tests.json` using the `harness-tests-template.json` scaffold. |
| Replace embedded FAQ with a Bedrock Knowledge Base (vector index) | Not yet implemented, the FAQ is currently substituted directly into the system prompt via the `{{FAQ}}` placeholder in `create_harness.py`. |
| Structured output for the classifier | Not applicable in this architecture, since classification happens implicitly inside a single system-prompt-driven harness rather than a separate classifier node, would apply if migrating to a Bedrock Flow with a dedicated classifier prompt node. |

---

## Author

<div align="center">

**Built with 🤍 by Katlego Mathebula**

*AWS AI & ML Scholars Program, Udacity, part of Accenture*

</div>
