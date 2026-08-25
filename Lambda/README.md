# Customer Support Chatbot with Amazon Bedrock AgentCore

A customer support chatbot for a fictional online shop, built on the Amazon Bedrock
AgentCore managed harness. All routing and behavior — bug reports, FAQ answering, and
human hand-off — is implemented entirely through a single system prompt (`system_prompt.txt`),
with no separate classifier or condition nodes.

## What It Does

The chatbot classifies every incoming customer message into exactly one of four categories
and follows the matching workflow:

- **Bug Report** — collects the bug description, steps to reproduce, and the customer's
  environment across the conversation (one question at a time), then files a ticket via the
  `create_bug_report` tool (a Lambda function exposed through an AgentCore Gateway) and
  relays the ticket ID back to the customer.
- **Platform Question** — answers questions about orders, shipping, returns, and payments
  using only the FAQ document embedded in the prompt (`online_shop_faq.md`). If the FAQ
  doesn't cover the question, the customer is redirected to human support.
- **Other Request** — anything outside the above two categories is politely redirected to
  the human support phone line.
- **Unclear / Greeting** — ambiguous or very short messages (e.g. "Hi") get a warm
  clarifying response instead of a guess.

## Architecture

- **Amazon Bedrock AgentCore managed harness** — runs the chatbot's agent loop and keeps
  stateful, multi-turn sessions.
- **Amazon Bedrock AgentCore Gateway** — exposes the bug-report Lambda to the model as the
  `create_bug_report` tool.
- **AWS Lambda** — implements `create_bug_report`, writing tickets to DynamoDB.
- **Amazon DynamoDB** — stores bug report tickets, keyed by `ticketId`.
- **Amazon Bedrock Evaluations** — LLM-as-a-judge automated testing (`Builtin.Correctness`)
  against `harness-tests.json`.

## Project Files

| File | Purpose |
|---|---|
| `system_prompt.txt` | The chatbot's system prompt — routing rules and workflows for all four categories |
| `cloudformation-tool.yaml` | Deploys the DynamoDB table, `create_bug_report` Lambda, and IAM roles |
| `cloudformation-testing.yaml` | Deploys the S3 bucket + IAM role used for Bedrock Evaluations |
| `setup_gateway.py` | Creates the AgentCore Gateway and registers the Lambda as a tool |
| `create_harness.py` | Creates/updates the managed harness from `system_prompt.txt` |
| `chat.py` | Terminal client for manually testing the chatbot in a multi-turn session |
| `online_shop_faq.md` | The embedded FAQ document |
| `harness-tests.json` | Test suite covering all routing paths |
| `generate-eval-dataset.py` | Runs the harness against the test suite and produces a JSONL dataset |
| `cleanup_agentcore.py` | Tears down the harness, gateway target, and gateway |
| `observations.md` | Written observations from the evaluation results |

## Setup and Usage

```bash
# 1. Deploy the tool stack (DynamoDB + Lambda + IAM roles)
aws cloudformation deploy \
  --template-file cloudformation-tool.yaml \
  --stack-name bug-report-tool-stack \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1

# 2. Create the gateway and register the tool
python setup_gateway.py

# 3. Create the harness from system_prompt.txt
python create_harness.py

# 4. Chat with the bot
python chat.py
```

## Testing and Evaluation

```bash
# Generate the eval dataset by running the test suite against the harness
python generate-eval-dataset.py --tests-json harness-tests.json

# Deploy the evaluation resources (S3 bucket + IAM role) — one-time setup
aws cloudformation deploy \
  --template-file cloudformation-testing.yaml \
  --stack-name bug-report-testing-stack \
  --capabilities CAPABILITY_NAMED_IAM \
  --region us-east-1

# Upload the dataset and create the evaluation job
aws s3 cp output_eval_dataset.jsonl s3://<EvalDatasetBucketName>/output_eval_dataset.jsonl --region us-east-1
aws bedrock create-evaluation-job --job-name <job-name> --role-arn <BedrockEvalRoleArn> ...
```

Results and analysis are in [`observations.md`](./observations.md).

## Cleanup

```bash
python cleanup_agentcore.py
aws s3 rm s3://<EvalDatasetBucketName> --recursive --region us-east-1
aws cloudformation delete-stack --stack-name bug-report-testing-stack --region us-east-1
aws cloudformation delete-stack --stack-name bug-report-tool-stack --region us-east-1
```