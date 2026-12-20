"""Render the isolated Step 8B rehearsal stack locally for review."""

from copy import deepcopy
import json

from backend.scripts.dynamo_template import template as table_template
from backend.scripts.serverless_template import PREFIX, ref, sub, template as serverless_template

REHEARSAL = "blanket-run-8b-expiry-race-synthetic"
TABLES = ("Centres", "Shelters", "Requests", "Volunteers", "Deliveries",
          "Reservations", "AuditEvents", "Idempotency")
PROBES = {"SuccessSchedule": "successful-release",
          "ExecutionFailureSchedule": "execution-failure",
          "DeliveryFailureSchedule": "delivery-failure"}
ARTIFACT = ("ArtifactBucket", "ArtifactKey", "ArtifactVersion", "ArtifactSHA256")
WORKER = ("ExpiryFailures", "ExpiryLogs", "ExpiryRole", "ExpiryFunction",
          "ExpiryVersion", "ExpiryLive", "ExpiryAsync", "ExpiryGroup",
          "SchedulerRole", "ExpiryFailureAlarm")


def template():
    live = serverless_template()
    resources = {}
    source_tables = table_template()["Resources"]
    for name in TABLES:
        resources[name] = deepcopy(source_tables[name])
        props = resources[name]["Properties"]
        props["TableName"] = REHEARSAL + "-" + name
        for tag in props["Tags"]:
            if tag["Key"] == "Environment":
                tag["Value"] = REHEARSAL
    for name in WORKER:
        # The reviewed runtime policies only reference their designated prefix.
        resources[name] = json.loads(json.dumps(live["Resources"][name]).replace(PREFIX, REHEARSAL))
    resources["ExpiryFailures"]["Properties"]["QueueName"] = REHEARSAL + "-failures"
    resources["ExpiryFailureAlarm"]["Properties"]["AlarmName"] = REHEARSAL + "-failures-visible"
    parameters = {k: live["Parameters"][k] for k in ARTIFACT}
    for logical, name in PROBES.items():
        parameters[logical + "At"] = {"Type": "String", "Default": "2099-01-01T00:00:00",
                                      "AllowedPattern": r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"}
        parameters[logical + "State"] = {"Type": "String", "Default": "DISABLED",
                                         "AllowedValues": ["DISABLED", "ENABLED"]}
        schedule = deepcopy(live["Resources"]["ExpirySchedule"])
        props = schedule["Properties"]
        props.update(Name=name, ScheduleExpression=sub("at(${" + logical + "At})"),
                     ScheduleExpressionTimezone="UTC", State=ref(logical + "State"))
        props["Target"]["Input"] = json.dumps({"probe": name})
        if logical == "DeliveryFailureSchedule":
            # Trust permits invocation only of the alias ARN, so an unqualified
            # ARN is rejected by IAM without reaching the function.
            props["Target"]["Arn"] = {"Fn::GetAtt": ["ExpiryFunction", "Arn"]}
        resources[logical] = schedule
    return {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Isolated BLANKET RUN Step 8B expiry rehearsal",
        "Rules": live["Rules"],
        "Parameters": parameters,
        "Resources": resources,
        "Outputs": {k: v for k, v in live["Outputs"].items()
                    if k in ("ExpiryFunction", "ExpiryFailureQueue")},
    }


if __name__ == "__main__":
    print(json.dumps(template(), indent=2))
