"""Read-only checks. Run from frontend with Node 24+ and requirements-contract.txt."""
import json
import subprocess
import unittest
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

HERE = Path(__file__).resolve().parent
DATASETS = HERE.parent / 'datasets'
API = yaml.safe_load((HERE.parent / 'docs/openapi.yaml').read_text(encoding='utf8'))
FILES = ['dashboard', 'centres', 'shelters', 'volunteers', 'donations', 'requests', 'deliveries']


def fixture(name):
    return json.loads((DATASETS / f'{name}.json').read_bytes())


def snapshot(empty=False):
    program = """
        import { readDemo } from './mock/fixtures.ts'
        import { reads } from './src/reads.ts'
        const keys = await Promise.all(reads.map(async k => [k, await readDemo(k, JSON.parse(process.argv[1]))]))
        console.log(JSON.stringify(Object.fromEntries(keys)))
    """
    return json.loads(subprocess.check_output(
        ['node', '--input-type=module', '-e', program, json.dumps(empty)], cwd=HERE))


def validate(schema, data):
    Draft202012Validator(dict(schema, components=API['components']),
                         format_checker=FormatChecker()).validate(data)


class DemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = snapshot()
        cls.blank = snapshot(empty=True)

    def test_shared_files_match_wire_responses(self):
        for name in FILES:
            with self.subTest(file=name):
                operation = API['paths']['/' + name]['get']
                payload = fixture(name)
                validate(operation['responses']['200']['content']['application/json']['schema'], payload)
                self.assertEqual(self.data[operation['operationId']], payload)

    def test_adapter_and_empty_scenario(self):
        operations = {p['get']['operationId']: p['get'] for p in API['paths'].values() if 'get' in p}
        self.assertEqual(self.data['health']['contract_version'], API['info']['version'])
        for key in self.data:
            with self.subTest(key=key):
                schema = operations[key]['responses']['200']['content']['application/json']['schema']
                validate(schema, self.data[key])
                validate(schema, self.blank[key])
                if key.startswith('list'):
                    self.assertEqual(self.blank[key], [])
        self.assertFalse(any(self.blank['getMap'].values()))
        self.assertTrue(all(v == 0 for k, v in self.blank['dashboard'].items() if k != 'data_mode'))

    def test_relationships(self):
        ids = {}
        for name, key in [('Centres','centre_id'), ('Shelters','shelter_id'), ('Volunteers','volunteer_id'),
                          ('Donations','donation_id'), ('Requests','request_id'), ('Deliveries','delivery_id')]:
            rows = self.data['list' + name]
            ids[key] = {r[key]:r for r in rows}
            self.assertEqual(len(ids[key]), len(rows))
        for donation in self.data['listDonations']:
            self.assertIn(donation['centre_id'], ids['centre_id'])
        for request in self.data['listRequests']:
            self.assertIn(request['shelter_id'], ids['shelter_id'])
            self.assertEqual(request['requested_quantity'], request['committed_quantity']
                             + request['delivered_quantity'] + request['remaining_quantity'])
            received = sum(d['received_quantity'] for d in self.data['listDeliveries']
                           if d['request_id'] == request['request_id'] and d['status'] == 'delivered')
            self.assertEqual(received, request['delivered_quantity'])
        for trip in self.data['listDeliveries']:
            self.assertIn(trip['centre_id'], ids['centre_id'])
            self.assertEqual(trip['shelter_id'], ids['request_id'][trip['request_id']]['shelter_id'])
            self.assertLessEqual(trip['quantity'], ids['volunteer_id'][trip['volunteer_id']]['capacity_blankets'])

    def test_map_has_authoritative_locations_and_active_deliveries_only(self):
        for name in ('volunteers', 'shelters', 'centres'):
            self.assertEqual(self.data['getMap'][name], fixture(name))
        active = {'pending_acceptance', 'reserved', 'en_route_pickup', 'in_transit', 'handover_pending'}
        self.assertEqual(self.data['getMap']['deliveries'],
                         [row for row in fixture('deliveries') if row['status'] in active])

    def test_priority_demo_includes_only_eligible_open_shelters(self):
        open_ids = {r['shelter_id'] for r in fixture('requests')
                    if r['remaining_quantity'] > 0 and r['status'] in {'pending_allocation', 'partially_allocated'}}
        expected = {s['shelter_id'] for s in fixture('shelters')
                    if s['status'] == 'active' and s['shelter_id'] in open_ids and s['unallocated_demand'] > 0}
        self.assertEqual({s['shelter_id'] for s in self.data['listPriorities']}, expected)

    def test_inventory_accounts_for_pickups_once(self):
        for centre in self.data['listCentres']:
            verified = sum(d['quantity'] for d in self.data['listDonations']
                           if d['centre_id'] == centre['centre_id'] and d['status'] == 'verified')
            picked_up = sum(d['quantity'] for d in self.data['listDeliveries']
                            if d['centre_id'] == centre['centre_id']
                            and d['status'] in ('in_transit', 'handover_pending', 'delivered'))
            self.assertEqual(verified - picked_up, centre['physical_stock'])
            self.assertEqual(centre['physical_stock'], centre['available_blankets'] + centre['reserved_blankets'])

    def test_outstanding_demand(self):
        total = 0
        for shelter in self.data['listShelters']:
            p = shelter['population']
            self.assertEqual(p['total'], sum(n for k,n in p.items() if k != 'total'))
            unmet = max(0, shelter['required_blankets'] - shelter['existing_blankets'] - shelter['committed_blankets'])
            self.assertEqual(unmet, shelter['unallocated_demand'])
            open_quantity = sum(r['remaining_quantity'] for r in self.data['listRequests']
                                if r['shelter_id'] == shelter['shelter_id']
                                and r['status'] in ('pending_allocation', 'partially_allocated'))
            self.assertLessEqual(open_quantity, unmet)
            total += unmet
        self.assertEqual(total, self.data['dashboard']['unmet_demand'])

    def test_offline_references_remain_separate(self):
        shelters = {s['shelter_id']:s for s in self.data['listShelters']}
        deliveries = {d['delivery_id'] for d in self.data['listDeliveries']}
        volunteers = {v['volunteer_id'] for v in self.data['listVolunteers']}
        latest = {}
        for row in fixture('reference/needs'):
            key = row['shelter_id']
            self.assertIn(key, shelters)
            if key not in latest or latest[key]['observed_at'] < row['observed_at']:
                latest[key] = row
        for key, row in latest.items():
            for field in ('population', 'existing_blankets', 'required_blankets'):
                self.assertEqual(row[field], shelters[key][field])
        for exercise in fixture('reference/emergencies'):
            self.assertIn(exercise['delivery_id'], deliveries)
            if exercise['backup_volunteer_id'] is not None:
                self.assertIn(exercise['backup_volunteer_id'], volunteers)
        self.assertEqual(set(self.data), {'health', 'getMap', 'listPriorities'} | {
            API['paths']['/' + name]['get']['operationId'] for name in FILES})


if __name__ == '__main__':
    unittest.main()
