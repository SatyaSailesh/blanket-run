"""Offline contract checks. No AWS calls. Run python -m unittest discover -s tests -p test_blanket_contract.py -v."""
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError
ROOT=Path(__file__).resolve().parents[1]
API=yaml.safe_load((ROOT/'docs/openapi.yaml').read_text(encoding='utf8'))
MOCK=json.loads((ROOT/'docs/mock-data/responses.json').read_text(encoding='utf8'))
ENTITIES=json.loads((ROOT/'docs/mock-data/entities.json').read_text(encoding='utf8'))
spec=importlib.util.spec_from_file_location('blanket_run',ROOT/'backend/app/contracts/blanket_run.py')
models=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=models
spec.loader.exec_module(models)
def check(schema, payload):
    root=dict(schema,components=API['components'])
    Draft202012Validator(root,format_checker=FormatChecker()).validate(payload)
    if '$ref' in schema:
        cls=getattr(models,schema['$ref'].split('/')[-1])
        obj=cls.model_validate_json(json.dumps(payload))
        assert obj.model_dump(mode='json')==payload,(cls,payload,obj.model_dump(mode='json'))
    elif schema.get('type')=='array':
        for entry in payload: check(schema['items'],entry)
class ContractTests(unittest.TestCase):
    def test_openapi_structure_and_refs(self):
        self.assertEqual(API['openapi'],'3.1.0')
        for name,s in API['components']['schemas'].items():
            Draft202012Validator.check_schema(s)
            check({'$ref':'#/components/schemas/'+name},ENTITIES[name])
        ops=[]
        for path,methods in API['paths'].items():
            for method,operation in methods.items():
                ops.append(operation['operationId'])
                self.assertIn('200',operation['responses'])
                if '{id}' in path: self.assertTrue(any(p['in']=='path' and p['required'] for p in operation['parameters']))
                if method=='post': self.assertTrue(any(p['name']=='Idempotency-Key' and p['required'] for p in operation['parameters']))
        self.assertEqual(len(ops),len(set(ops)))
        self.assertEqual(set(ops),set(MOCK))
    def test_all_endpoint_examples(self):
        for path,methods in API['paths'].items():
            for method,operation in methods.items():
                with self.subTest(operation=operation['operationId']):
                    fixture=MOCK[operation['operationId']]
                    self.assertEqual(fixture['path'],path)
                    self.assertEqual(fixture['method'],method.upper())
                    if 'requestBody' in operation:
                        check(operation['requestBody']['content']['application/json']['schema'],fixture['request'])
                    else: self.assertIsNone(fixture['request'])
                    check(operation['responses']['200']['content']['application/json']['schema'],fixture['response'])
                    for code,r in operation['responses'].items():
                        if code!='200': check(r['content']['application/json']['schema'],ENTITIES['Error'])
    def test_negative_examples(self):
        for name,payload in [('Centre',dict(ENTITIES['Centre'],available_blankets=-1)),('Delivery',dict(ENTITIES['Delivery'],status='invented')),('RequestCreate',dict(ENTITIES['RequestCreate'],requested_quantity=0)),('Coordinate',dict(ENTITIES['Coordinate'],latitude=100)),('Centre',dict(ENTITIES['Centre'],stock=4))]:
            with self.subTest(name=name):
                with self.assertRaises(Exception): check({'$ref':'#/components/schemas/'+name},payload)
                with self.assertRaises(ValidationError): getattr(models,name).model_validate_json(json.dumps(payload))
    def test_example_business_invariants(self):
        c=ENTITIES['Centre']; self.assertEqual(c['physical_stock'],c['available_blankets']+c['reserved_blankets'])
        sh=ENTITIES['Shelter']; p=sh['population']
        self.assertEqual(p['total'],sum(v for k,v in p.items() if k!='total'))
        self.assertEqual(sh['unallocated_demand'],max(0,sh['required_blankets']-sh['existing_blankets']-sh['committed_blankets']))
        r=ENTITIES['ShelterRequest']; self.assertEqual(r['remaining_quantity'],r['requested_quantity']-r['committed_quantity']-r['delivered_quantity'])
    def test_generated_files_reproducible(self):
        paths=['docs/openapi.yaml','docs/mock-data/responses.json','docs/mock-data/entities.json','docs/API_ENDPOINTS.md','backend/app/contracts/blanket_run.py','frontend/src/blanket-run-contract/types.ts','frontend/src/blanket-run-contract/operations.ts']
        before={p:(ROOT/p).read_bytes() for p in paths}
        subprocess.run([sys.executable,str(ROOT/'scripts/build_blanket_contract.py')],check=True)
        self.assertEqual(before,{p:(ROOT/p).read_bytes() for p in paths})
    def test_standard_openapi_validator(self):
        try: from openapi_spec_validator import validate
        except ImportError: self.skipTest('Install requirements-contract.txt for full OpenAPI spec validator')
        validate(API)
if __name__=='__main__': unittest.main()
