"""Check the isolated CloudFormation template and SDK shapes without creating clients."""

import json
import re
import unittest

import yaml
from botocore.session import get_session
from botocore.validate import validate_parameters

from backend.app.config import BACKEND
from backend.scripts.deployment_plan import plan


def check_rotation_compatibility(pool, client):
    """CloudFormation and SDK shape checks miss these cross-resource constraints."""
    if client.get("RefreshTokenRotation", {}).get("Feature") != "ENABLED":
        return
    if pool.get("UserPoolTier") not in {"ESSENTIALS", "PLUS"}:
        raise ValueError("Refresh-token rotation requires Essentials or Plus")
    # Omitting ExplicitAuthFlows enables ALLOW_REFRESH_TOKEN_AUTH by default.
    flows = client.get("ExplicitAuthFlows")
    if not flows or "ALLOW_REFRESH_TOKEN_AUTH" in flows:
        raise ValueError("Rotation requires explicitly excluding ALLOW_REFRESH_TOKEN_AUTH")


class CognitoTemplate(unittest.TestCase):
    def setUp(self):
        self.spec = yaml.safe_load((BACKEND / "aws/cognito.template.yaml").read_text(encoding="utf-8"))
        self.resources = self.spec["Resources"]
        self.pool = self.resources["UserPool"]["Properties"]
        self.client = self.resources["BrowserClient"]["Properties"]

    def test_sydney_only_no_users_iam_database_or_side_effects(self):
        self.assertEqual({k: r["Type"] for k, r in self.resources.items()}, {
            "UserPool": "AWS::Cognito::UserPool", "BrowserClient": "AWS::Cognito::UserPoolClient",
            "ApiScope": "AWS::Cognito::UserPoolResourceServer", "HostedDomain": "AWS::Cognito::UserPoolDomain",
        })
        self.assertEqual(self.spec["Rules"]["SydneyOnly"]["Assertions"][0]["Assert"]["Fn::Equals"],
                         [{"Ref": "AWS::Region"}, "ap-southeast-2"])
        self.assertEqual(self.resources["UserPool"]["DeletionPolicy"], "Retain")
        self.assertEqual(self.pool["DeletionProtection"], "ACTIVE")
        self.assertEqual(self.pool["IssuerConfiguration"]["Type"], "ORIGINAL")
        self.assertTrue(self.pool["AdminCreateUserConfig"]["AllowAdminCreateUserOnly"])
        self.assertEqual(self.pool["EnabledMfas"], ["SOFTWARE_TOKEN_MFA"])
        self.assertEqual(self.pool["MfaConfiguration"], "ON")
        self.assertEqual(self.pool["AutoVerifiedAttributes"], ["email"])
        self.assertEqual(self.pool["UserPoolTier"], "ESSENTIALS")
        self.assertEqual(self.resources["HostedDomain"]["Properties"]["ManagedLoginVersion"], 1)

    def test_rotation_is_supported_by_the_deployed_tier_and_auth_flows(self):
        self.assertEqual(self.client["UserPoolId"], {"Ref": "UserPool"})
        self.assertEqual(self.client["RefreshTokenRotation"], {
            "Feature": "ENABLED", "RetryGracePeriodSeconds": 5,
        })
        check_rotation_compatibility(self.pool, self.client)

    def test_reject_lite_with_rotation_even_when_sdk_shapes_are_valid(self):
        with self.assertRaisesRegex(ValueError, "Essentials or Plus"):
            check_rotation_compatibility({**self.pool, "UserPoolTier": "LITE"}, self.client)

    def test_reject_explicit_or_default_refresh_auth_with_rotation(self):
        for flows in (None, ["ALLOW_USER_SRP_AUTH", "ALLOW_REFRESH_TOKEN_AUTH"]):
            with self.subTest(flows=flows):
                client = self.client.copy()
                if flows is None:
                    client.pop("ExplicitAuthFlows")
                else:
                    client["ExplicitAuthFlows"] = flows
                with self.assertRaisesRegex(ValueError, "ALLOW_REFRESH_TOKEN_AUTH"):
                    check_rotation_compatibility(self.pool, client)

    def test_public_code_client_and_gateway_agree_on_scope(self):
        client = self.client
        self.assertFalse(client["GenerateSecret"])
        self.assertTrue(client["AllowedOAuthFlowsUserPoolClient"])
        self.assertEqual(client["AllowedOAuthFlows"], ["code"])
        self.assertEqual(client["SupportedIdentityProviders"], ["COGNITO"])
        self.assertEqual(client["WriteAttributes"], ["email"])
        self.assertTrue(client["EnableTokenRevocation"])
        self.assertEqual(client["ExplicitAuthFlows"], ["ALLOW_USER_SRP_AUTH"])
        self.assertEqual((client["AccessTokenValidity"], client["TokenValidityUnits"]["AccessToken"]), (10, "minutes"))
        api = self.resources["ApiScope"]["Properties"]
        scope = api["Identifier"] + "/" + api["Scopes"][0]["ScopeName"]
        self.assertEqual(client["AllowedOAuthScopes"],
                         ["openid", "email", scope, "aws.cognito.signin.user.admin"])
        self.assertEqual(scope, "blanket-run/access")
        self.assertEqual(self.spec["Outputs"]["AccessScope"]["Value"], scope)
        deployment = plan()
        self.assertEqual(deployment["http_api"]["jwt"]["authorizationScopes"], [scope])
        self.assertEqual(len(deployment["tables_string_partition_keys"]), 17)
        self.assertNotIn("geo-routes:", json.dumps(deployment["iam"]))
        for mode in ("api", "cognito_development"):
            grants = [s for s in deployment["iam"][mode]["Statement"] if "-Users" in str(s["Resource"])]
            self.assertEqual([s["Action"] for s in grants], [["dynamodb:GetItem"]])

    def test_exact_callback_and_logout_origin(self):
        origin = self.spec["Parameters"]["FrontendOrigin"]
        hosted = self.spec["Parameters"]["ProductionFrontendOrigin"]
        self.assertEqual(origin["Default"], "http://localhost:5173")
        self.assertEqual(hosted["Default"], "")
        self.assertRegex("", f'^(?:{hosted["AllowedPattern"]})$')
        self.assertTrue(re.fullmatch(hosted["AllowedPattern"], "https://submission.example.org"))
        self.assertFalse(re.fullmatch(hosted["AllowedPattern"], "http://localhost:5173"))
        self.assertEqual(self.spec["Conditions"]["HasProductionFrontend"],
                         {"Fn::Not": [{"Fn::Equals": [{"Ref": "ProductionFrontendOrigin"}, ""]}]})
        for valid in ("http://localhost:5173", "https://app.example.org"):
            self.assertTrue(re.fullmatch(origin["AllowedPattern"], valid))
        for bad in ("http://example.org", "https://*.example.org", "https://example.org/next",
                    "https://demo@example.org", "https://example.org?next=other", "http://localhost:5173.fake"):
            self.assertFalse(re.fullmatch(origin["AllowedPattern"], bad))
            self.assertFalse(re.fullmatch(hosted["AllowedPattern"], bad))
        for key, output, path in (("CallbackURLs", "RedirectUri", "/auth/callback"), ("LogoutURLs", "LogoutUri", "/")):
            self.assertEqual(self.client[key], [
                {"Fn::Sub": "${FrontendOrigin}" + path},
                {"Fn::If": ["HasProductionFrontend", {"Fn::Sub": "${ProductionFrontendOrigin}" + path},
                            {"Ref": "AWS::NoValue"}]},
            ])
            self.assertEqual(self.client[key][0], self.spec["Outputs"][output]["Value"])
        self.assertEqual([name for name, resource in self.resources.items()
                          if "ProductionFrontendOrigin" in json.dumps(resource)], ["BrowserClient"])

    def test_cognito_sdk_parameter_models(self):
        session = get_session()
        self.assertIn("ap-southeast-2", session.get_available_regions("cognito-idp"))
        model = session.get_service_model("cognito-idp")
        params = {"FrontendOrigin": "http://localhost:5173", "DomainSuffix": "abcdef123456",
                  "UserPool": "ap-southeast-2_Offline", "ProductionFrontendOrigin": "", "AWS::NoValue": None}

        def resolve(value):
            if isinstance(value, list):
                return [resolved for item in value if (resolved := resolve(item)) is not None]
            if isinstance(value, dict):
                if "Ref" in value:
                    return params[value["Ref"]]
                if "Fn::If" in value:
                    condition, yes, no = value["Fn::If"]
                    self.assertEqual(condition, "HasProductionFrontend")
                    return resolve(yes if params["ProductionFrontendOrigin"] else no)
                if "Fn::Sub" in value:
                    return re.sub(r"\$\{(\w+)\}", lambda m: params[m.group(1)], value["Fn::Sub"])
                return {k: resolve(v) for k, v in value.items()}
            return value

        for name, operation in (("UserPool", "CreateUserPool"), ("BrowserClient", "CreateUserPoolClient"),
                                ("ApiScope", "CreateResourceServer"), ("HostedDomain", "CreateUserPoolDomain")):
            properties = resolve(self.resources[name]["Properties"])
            if name == "UserPool":
                properties["PoolName"] = properties.pop("UserPoolName")
                # CloudFormation combines pool creation and the separate MFA setting.
                mfa = {"UserPoolId": params[name], "MfaConfiguration": properties["MfaConfiguration"],
                       "SoftwareTokenMfaConfiguration": {"Enabled": "SOFTWARE_TOKEN_MFA" in properties.pop("EnabledMfas")}}
                validate_parameters(mfa, model.operation_model("SetUserPoolMfaConfig").input_shape)
            validate_parameters(properties, model.operation_model(operation).input_shape)
        params["ProductionFrontendOrigin"] = "https://submission.example.org"
        browser = resolve(self.client)
        self.assertEqual(browser["CallbackURLs"], [
            "http://localhost:5173/auth/callback", "https://submission.example.org/auth/callback",
        ])
        self.assertEqual(browser["LogoutURLs"], ["http://localhost:5173/", "https://submission.example.org/"])
        validate_parameters(browser, model.operation_model("CreateUserPoolClient").input_shape)
