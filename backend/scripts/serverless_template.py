"""Render the Sydney development serverless template without AWS calls."""

import argparse
import json
from pathlib import Path
import re
import sys

from backend.app.config import LOCAL_FRONTEND_ORIGIN
from backend.scripts.deployment_plan import plan

PREFIX = "blanket-run-dev-synthetic"
REGION = "ap-southeast-2"
HOST_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
OPTIONAL_HTTPS_ORIGIN = rf"(?:https://{HOST_LABEL}(?:\.{HOST_LABEL})+)?"
TEMPLATE = Path(__file__).resolve().parents[1] / "aws" / "serverless.template.json"


def ref(name):
    return {"Ref": name}


def sub(value):
    return {"Fn::Sub": value}


def attr(name, field="Arn"):
    return {"Fn::GetAtt": [name, field]}


def permit(action, resource):
    return {"Effect": "Allow", "Action": action, "Resource": resource}


def role(service, name, statements, condition=None):
    trust = {"Effect": "Allow", "Principal": {"Service": service}, "Action": "sts:AssumeRole"}
    if condition:
        trust["Condition"] = condition
    return {
        "AssumeRolePolicyDocument": {"Version": "2012-10-17", "Statement": [trust]},
        "Policies": [{"PolicyName": name,
                      "PolicyDocument": {"Version": "2012-10-17", "Statement": statements}}],
    }


def runtime_policy(document):
    def resources(value):
        arn = (value.replace("arn:aws:", "arn:${AWS::Partition}:")
               .replace("<region>", "${AWS::Region}").replace("<account-id>", "${AWS::AccountId}")
               .replace("<prefix>", PREFIX + "-svc" if ":logs:" in value else PREFIX))
        return sub(arn)

    for statement in document["Statement"]:
        resource = statement["Resource"]
        yield {**statement, "Resource": ([resources(arn) for arn in resource]
                                         if isinstance(resource, list) else resources(resource))}


def template():
    design = plan()
    result = {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "BLANKET RUN Sydney synthetic API and reservation expiry using existing data and identity",
        "Parameters": {
            "ArtifactBucket": {"Type": "String", "AllowedPattern": "[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]"},
            "ArtifactKey": {"Type": "String", "AllowedPattern": "blanket-run/releases/[a-f0-9]{64}\\.zip"},
            "ArtifactVersion": {"Type": "String", "MinLength": 1},
            "ArtifactSHA256": {"Type": "String", "AllowedPattern": "[A-Za-z0-9+/]{43}="},
            "CognitoUserPoolId": {"Type": "String", "AllowedPattern": REGION + "_[A-Za-z0-9]+"},
            "CognitoClientId": {"Type": "String", "AllowedPattern": "[A-Za-z0-9]+"},
            "ProductionFrontendOrigin": {"Type": "String", "Default": "", "AllowedPattern": OPTIONAL_HTTPS_ORIGIN,
                                         "Description": "Optional exact HTTPS origin added at API Gateway"},
            "ExpiryState": {"Type": "String", "Default": "DISABLED", "AllowedValues": ["DISABLED", "ENABLED"]},
        },
        "Rules": {"SydneyOnly": {"Assertions": [{
            "Assert": {"Fn::Equals": [ref("AWS::Region"), REGION]},
            "AssertDescription": "The existing data and Cognito pool are in Sydney",
        }]}},
        "Conditions": {"HasProductionFrontend": {
            "Fn::Not": [{"Fn::Equals": [ref("ProductionFrontendOrigin"), ""]}],
        }},
        "Resources": {},
    }
    resources = result["Resources"]

    def add(name, kind, **properties):
        resources[name] = {"Type": "AWS::" + kind, "Properties": properties}

    add("ExpiryFailures", "SQS::Queue", SqsManagedSseEnabled=True, MessageRetentionPeriod=604800)
    for logical, name, timeout, memory, concurrency in (
        ("Api", "api", 28, 512, 5), ("Expiry", "expiry", 60, 256, 1),
    ):
        function_name = f"{PREFIX}-svc-{name}"
        add(logical + "Logs", "Logs::LogGroup", LogGroupName="/aws/lambda/" + function_name,
            RetentionInDays=14)
        statements = list(runtime_policy(design["iam"][name]))
        if name == "expiry":
            statements.append(permit("sqs:SendMessage", attr("ExpiryFailures")))
        add(logical + "Role", "IAM::Role", **role("lambda.amazonaws.com", name, statements))
        common = {"APP_ENV": "production", "DATA_MODE": "synthetic", "TABLE_PREFIX": PREFIX,
                  "REPOSITORY_BACKEND": "dynamodb", "ROUTING_MODE": "simulated", "ROUTING_FALLBACK": "disabled"}
        if name == "api":
            common.update(AUTH_MODE="cognito", COGNITO_USER_POOL_ID=ref("CognitoUserPoolId"),
                          COGNITO_CLIENT_ID=ref("CognitoClientId"), COGNITO_SCOPE="blanket-run/access",
                          CORS_ORIGINS=LOCAL_FRONTEND_ORIGIN)
        add(logical + "Function", "Lambda::Function", FunctionName=function_name, Runtime="python3.12",
            Architectures=["x86_64"], Handler=design["handlers"][name], Role=attr(logical + "Role"),
            Code={"S3Bucket": ref("ArtifactBucket"), "S3Key": ref("ArtifactKey"),
                  "S3ObjectVersion": ref("ArtifactVersion")},
            MemorySize=memory, Timeout=timeout, ReservedConcurrentExecutions=concurrency,
            Environment={"Variables": common},
            LoggingConfig={"LogFormat": "JSON", "ApplicationLogLevel": "INFO", "SystemLogLevel": "WARN",
                           "LogGroup": ref(logical + "Logs")})
        add(logical + "Version", "Lambda::Version", FunctionName=ref(logical + "Function"),
            CodeSha256=ref("ArtifactSHA256"), Description=ref("ArtifactVersion"))
        add(logical + "Live", "Lambda::Alias", Name="live", FunctionName=ref(logical + "Function"),
            FunctionVersion=attr(logical + "Version", "Version"))

    add("HttpApi", "ApiGatewayV2::Api", Name=PREFIX + "-http", ProtocolType="HTTP",
        CorsConfiguration={"AllowOrigins": [LOCAL_FRONTEND_ORIGIN, {
            "Fn::If": ["HasProductionFrontend", ref("ProductionFrontendOrigin"), ref("AWS::NoValue")],
        }], "AllowCredentials": False,
                           "AllowMethods": ["GET", "POST", "OPTIONS"],
                           "AllowHeaders": ["Authorization", "Content-Type", "Idempotency-Key"], "MaxAge": 300})
    add("GatewayLogs", "Logs::LogGroup", RetentionInDays=14)
    add("HttpStage", "ApiGatewayV2::Stage", ApiId=ref("HttpApi"), StageName="$default", AutoDeploy=True,
        DefaultRouteSettings={"ThrottlingBurstLimit": 20, "ThrottlingRateLimit": 10},
        AccessLogSettings={"DestinationArn": attr("GatewayLogs"), "Format": json.dumps({
            "request_id": "$context.requestId", "status": "$context.status",
            "response_ms": "$context.responseLatency", "integration_status": "$context.integrationStatus",
        }, separators=(",", ":"))})
    add("Jwt", "ApiGatewayV2::Authorizer", ApiId=ref("HttpApi"), Name="CognitoAccessToken",
        AuthorizerType="JWT", IdentitySource=["$request.header.Authorization"],
        JwtConfiguration={"Audience": [ref("CognitoClientId")],
                          "Issuer": sub("https://cognito-idp.${AWS::Region}.${AWS::URLSuffix}/${CognitoUserPoolId}")})
    add("Proxy", "ApiGatewayV2::Integration", ApiId=ref("HttpApi"), IntegrationType="AWS_PROXY",
        IntegrationUri=ref("ApiLive"), PayloadFormatVersion="2.0", TimeoutInMillis=29000)
    add("GatewayInvoke", "Lambda::Permission", FunctionName=ref("ApiLive"), Action="lambda:InvokeFunction",
        Principal="apigateway.amazonaws.com", SourceAccount=ref("AWS::AccountId"),
        SourceArn=sub("arn:${AWS::Partition}:execute-api:${AWS::Region}:${AWS::AccountId}:${HttpApi}/$default/*/api/v1/*"))
    for key, authorization in design["http_api"]["routes"].items():
        name = "Route" + "".join(part.title() for part in re.findall(r"[a-zA-Z0-9]+", key))
        options = {"AuthorizerId": ref("Jwt"), "AuthorizationScopes": ["blanket-run/access"]} if authorization == "JWT" else {}
        add(name, "ApiGatewayV2::Route", ApiId=ref("HttpApi"), RouteKey=key,
            AuthorizationType=authorization, Target=sub("integrations/${Proxy}"), **options)

    add("ExpiryGroup", "Scheduler::ScheduleGroup", Name=PREFIX + "-expiry")
    add("SchedulerRole", "IAM::Role", **role("scheduler.amazonaws.com", "InvokeExpiryOnly", [
        permit("lambda:InvokeFunction", ref("ExpiryLive")), permit("sqs:SendMessage", attr("ExpiryFailures")),
    ], {"StringEquals": {"aws:SourceAccount": ref("AWS::AccountId"), "aws:SourceArn": attr("ExpiryGroup")}}))
    add("ExpiryAsync", "Lambda::EventInvokeConfig", FunctionName=ref("ExpiryFunction"), Qualifier="live",
        MaximumEventAgeInSeconds=120, MaximumRetryAttempts=1,
        DestinationConfig={"OnFailure": {"Destination": attr("ExpiryFailures")}})
    resources["ExpiryAsync"]["DependsOn"] = "ExpiryLive"
    add("ExpirySchedule", "Scheduler::Schedule", Name="release-pre-pickup-holds", GroupName=ref("ExpiryGroup"),
        State=ref("ExpiryState"), ScheduleExpression="rate(1 minute)", FlexibleTimeWindow={"Mode": "OFF"},
        Target={"Arn": ref("ExpiryLive"), "RoleArn": attr("SchedulerRole"), "Input": "{}",
                "RetryPolicy": {"MaximumEventAgeInSeconds": 120, "MaximumRetryAttempts": 1},
                "DeadLetterConfig": {"Arn": attr("ExpiryFailures")}})
    resources["ExpirySchedule"]["DependsOn"] = "ExpiryAsync"
    add("ExpiryFailureAlarm", "CloudWatch::Alarm", Namespace="AWS/SQS",
        MetricName="ApproximateNumberOfMessagesVisible", Statistic="Maximum", Period=60, EvaluationPeriods=1,
        Threshold=1, ComparisonOperator="GreaterThanOrEqualToThreshold", TreatMissingData="notBreaching",
        Dimensions=[{"Name": "QueueName", "Value": attr("ExpiryFailures", "QueueName")}])
    result["Outputs"] = {"ApiBaseUrl": {"Value": sub("${HttpApi.ApiEndpoint}/api/v1")},
                         "ApiFunction": {"Value": ref("ApiLive")}, "ExpiryFunction": {"Value": ref("ExpiryLive")},
                         "ExpiryFailureQueue": {"Value": ref("ExpiryFailures")}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    content = json.dumps(template(), indent=2) + "\n"
    if args.write:
        TEMPLATE.write_text(content, encoding="utf-8")
    elif args.check:
        if not TEMPLATE.exists() or TEMPLATE.read_text(encoding="utf-8") != content:
            raise SystemExit("Serverless template differs from the contract or deployment plan")
        print("Serverless template matches the frozen contract and current permission plan")
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    main()
