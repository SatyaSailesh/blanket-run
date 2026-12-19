"""Explicit write test for one EMPTY disposable stack. Never included in test discovery."""

import argparse
import json
import unittest

from backend.app.dynamo_access import connect
from backend.app.dynamo_repository import KEYS
from backend.scripts.dynamo_check import reconcile, target_arguments
from backend.tests.reservation_cases import ReservationCases

CASES = {
    "stock": ReservationCases.test_two_thirties_from_fifty_one_wins,
    "demand": ReservationCases.test_two_requests_compete_for_same_demand,
    "volunteer": ReservationCases.test_two_assignments_one_volunteer,
    "retry": ReservationCases.test_concurrent_retries_share_the_same_multi_task_approval,
    "request": ReservationCases.test_two_plans_cannot_commit_the_same_request_twice,
}


def run_case(repo, scenario):
    if not repo.prefix.endswith("-race-synthetic"):
        raise ValueError("Use a dedicated -race-synthetic stack")
    # Exclusive operator window required. The role can count rows, including Users.
    for table in KEYS:
        result = repo.client.scan(TableName=repo.table(table), ConsistentRead=True, Select="COUNT", Limit=1)
        if result["Count"] or result.get("LastEvaluatedKey"):
            raise ValueError("Test stack must be empty. No automatic cleanup.")

    class Race(ReservationCases, unittest.TestCase):
        pass

    case = Race()
    case.repo = repo
    CASES[scenario](case)
    return reconcile(repo, None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target_arguments(parser)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--allow-test-writes", required=True, action="store_true")
    args = parser.parse_args()
    if not args.prefix.endswith("-race-synthetic"):
        parser.error("Only an isolated -race-synthetic stack is allowed")
    repo = connect(args.profile, args.region, args.approved_account, args.prefix)
    print(json.dumps(run_case(repo, args.case), indent=2))


if __name__ == "__main__":
    main()
