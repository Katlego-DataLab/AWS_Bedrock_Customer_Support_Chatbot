import boto3

client = boto3.client("bedrock", region_name="us-east-1")

response = client.create_evaluation_job(
    jobName="support-chatbot-eval-run-3",
    roleArn="arn:aws:iam::994657526281:role/bedrock-eval-role",
    evaluationConfig={
        "automated": {
            "datasetMetricConfigs": [
                {
                    "taskType": "General",
                    "dataset": {
                        "name": "support-chatbot-eval-dataset",
                        "datasetLocation": {
                            "s3Uri": "s3://udacity-agentic-engineer-c1-eval-994657526281/output_eval_dataset.jsonl"
                        }
                    },
                    "metricNames": ["Builtin.Correctness"]
                }
            ],
            "evaluatorModelConfig": {
                "bedrockEvaluatorModels": [
                    {"modelIdentifier": "amazon.nova-pro-v1:0"}
                ]
            }
        }
    },
    inferenceConfig={
        "models": [
            {"precomputedInferenceSource": {"inferenceSourceIdentifier": "my-support-chatbot"}}
        ]
    },
    outputDataConfig={
        "s3Uri": "s3://udacity-agentic-engineer-c1-eval-994657526281/results/"
    }
)

print(response)