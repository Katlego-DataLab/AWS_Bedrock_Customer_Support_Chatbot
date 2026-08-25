import boto3
print("boto3 version:", boto3.__version__)

c = boto3.client("bedrock-agentcore-control", region_name="us-east-1")
methods = [m for m in dir(c) if "harness" in m.lower()]
print("harness-related methods:", methods)