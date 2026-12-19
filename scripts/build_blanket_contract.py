"""Contract authoring source. Run from any directory; generates all interfaces and examples."""
from pathlib import Path
import json
import yaml
ROOT=Path(__file__).resolve().parents[1]
S={}
EX={}
def f(t, example, **kw):
    return (dict(type=t, **kw), example)
def s(v='DEMO', **kw): return f('string',v,**kw)
def i(v=0, **kw): return f('integer',v,minimum=kw.pop('minimum',0),**kw)
def n(v=0.0, **kw): return f('number',v,**kw)
def b(v=True): return f('boolean',v)
def e(v, *choices): return s(v,enum=list(choices))
def ref(name): return ({'$ref':'#/components/schemas/'+name},EX[name])
def arr(item, count=1): return ({'type':'array','items':item[0]},[item[1]]*count)
def model(model_name, **fields):
    S[model_name]={'type':'object','additionalProperties':False,'required':list(fields),'properties':{k:v[0] for k,v in fields.items()}}
    EX[model_name]={k:v[1] for k,v in fields.items()}
def write(path, content):
    p=ROOT/path; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(content,encoding='utf-8')
def dump(x): return json.dumps(x,indent=2,ensure_ascii=False)+'\n'
id=lambda v:s(v,minLength=1,maxLength=80)
qty=lambda v:i(v,minimum=1)
status=lambda v:e(v,'pending_acceptance','reserved','en_route_pickup','in_transit','handover_pending','delivered','cancelled','expired')
stamp=s('2026-12-19T06:00:00Z',format='date-time')
model('Coordinate',latitude=n(28.70,minimum=-90,maximum=90),longitude=n(77.10,minimum=-180,maximum=180))
model('Population',children_0_7=i(20),residents_8_59=i(45),elderly_60_69=i(15),elderly_70_79=i(10),elderly_80_89=i(8),elderly_90_plus=i(2),total=i(100))
model('CentreCreate',name=s('Demo Rohini Centre'),contact_name=s('Demo contact'),contact_number=s('DEMO-C001'),address=s('Rohini, Delhi (fictional facility)'),location=ref('Coordinate'),initial_stock=i(150))
model('Centre',centre_id=id('C001'),name=s('Demo Rohini Centre'),contact_name=s('Demo contact'),contact_number=s('DEMO-C001'),address=s('Rohini, Delhi (fictional facility)'),location=ref('Coordinate'),physical_stock=i(150),available_blankets=i(120),reserved_blankets=i(30),status=e('active','active','inactive'))
model('Weather',temperature_c=n(7.0),apparent_temperature_c=n(5.0),forecast_min_c=n(4.0),observed_at=stamp,source=e('simulated','live','cached','simulated','unavailable'),stale=b(False))
model('ShelterCreate',name=s('Demo Shelter'),contact_name=s('Demo manager'),contact_number=s('DEMO-S001'),address=s('Delhi (fictional facility)'),location=ref('Coordinate'),population=ref('Population'),existing_blankets=i(20),required_blankets=i(100))
model('Priority',score=n(82.5,minimum=0,maximum=100),level=e('high','high','medium','low'),weather=n(90,minimum=0,maximum=100),vulnerability=n(80,minimum=0,maximum=100),shortage=n(80,minimum=0,maximum=100),urgency=n(100,minimum=0,maximum=100),waiting=n(50,minimum=0,maximum=100),explanation=s('Cold forecast, vulnerable residents and shortage'),algorithm_version=s('v1'))
model('Shelter',shelter_id=id('S001'),name=s('Demo Shelter'),contact_name=s('Demo manager'),contact_number=s('DEMO-S001'),address=s('Delhi (fictional facility)'),location=ref('Coordinate'),population=ref('Population'),existing_blankets=i(20),required_blankets=i(100),committed_blankets=i(30),unallocated_demand=i(50),weather=ref('Weather'),priority=ref('Priority'),status=e('active','pending_verification','active','inactive'))
model('VolunteerApply',name=s('Demo Volunteer'),contact_number=s('DEMO-V001'),email=s('volunteer@example.invalid'),address=s('Delhi (fictional)'),location=ref('Coordinate'),vehicle_type=e('car','bike','car','van','truck','none'),capacity_blankets=i(50),available=b(),verification_document_id=s('DEMO-DOC-1'),license_document_id=s('DEMO-LIC-1'))
model('Volunteer',volunteer_id=id('V001'),name=s('Demo Volunteer'),contact_number=s('DEMO-V001'),location=ref('Coordinate'),vehicle_type=e('car','bike','car','van','truck','none'),capacity_blankets=i(50),status=e('available','available','assigned','unavailable'),active_delivery_id=s(''),verification_status=e('approved','pending_verification','approved','rejected'))
model('Application',application_id=id('APP001'),status=e('pending_verification','pending_verification','approved','rejected'))
model('Approval',approved=b(),reason=s('Demo verification'))
model('Availability',available=b(),location=ref('Coordinate'))
model('DonationCreate',centre_id=id('C001'),donor_name=s('Demo Donor'),quantity=qty(30))
model('Donation',donation_id=id('DON001'),centre_id=id('C001'),donor_name=s('Demo Donor'),quantity=qty(30),status=e('pending','pending','verified','rejected'),created_at=stamp)
model('DonationVerify',accepted_quantity=i(30))
model('RequestCreate',shelter_id=id('S001'),requested_quantity=qty(80),urgency=e('high','low','medium','high'),reason=s('Cold forecast'))
model('ShelterRequest',request_id=id('REQ001'),shelter_id=id('S001'),requested_quantity=qty(80),committed_quantity=i(30),delivered_quantity=i(0),remaining_quantity=i(50),priority=ref('Priority'),status=e('partially_allocated','pending_allocation','partially_allocated','allocated','fulfilled','cancelled'),created_at=stamp)
model('AllocationInput',request_id=id('REQ001'))
model('Route',distance_km=n(8.2,minimum=0),duration_minutes=n(25,minimum=0),geometry=arr(ref('Coordinate'),2),source=e('simulated','amazon_location','cached','simulated'),calculated_at=stamp)
EX['Route']['geometry']=[{'latitude':28.70,'longitude':77.10},{'latitude':28.66,'longitude':77.17}]
model('AllocationCandidate',centre_id=id('C001'),volunteer_id=id('V001'),shelter_id=id('S001'),quantity=qty(30),route=ref('Route'))
model('AllocationPlan',plan_id=id('PLAN001'),request_id=id('REQ001'),candidates=arr(ref('AllocationCandidate')),unallocated_quantity=i(50),expires_at=stamp)
model('AllocationApprove',plan_id=id('PLAN001'))
model('Delivery',delivery_id=id('DEL001'),request_id=id('REQ001'),centre_id=id('C001'),shelter_id=id('S001'),volunteer_id=id('V001'),quantity=qty(30),received_quantity=i(0),status=status('reserved'),route=ref('Route'),position=ref('Coordinate'),tracking_mode=e('simulated','simulated','gps'),reservation_expires_at=stamp,updated_at=stamp)
model('AllocationResult',deliveries=arr(ref('Delivery')),unallocated_quantity=i(50))
model('Pickup',quantity=qty(30))
model('Completion',received_quantity=i(30),confirmation_code=s('DEMO-CODE',minLength=1))
model('Emergency',reason=e('vehicle_breakdown','vehicle_breakdown','road_blockage','unavailable','other'),position=ref('Coordinate'),note=s('Demo breakdown'))
model('Handover',backup_volunteer_id=id('V002'),quantity=qty(30),confirmation_code=s('DEMO-HANDOVER'))
model('LocationUpdate',position=ref('Coordinate'),tracking_mode=e('simulated','simulated','gps'))
model('Cancel',reason=s('Demo cancellation'))
model('Dashboard',centres=i(20),shelters=i(50),volunteers=i(100),available_blankets=i(4970),reserved_blankets=i(30),in_transit_blankets=i(0),delivered_blankets=i(0),pending_requests=i(1),active_deliveries=i(1),emergency_requests=i(0),unmet_demand=i(50),data_mode=e('synthetic','synthetic','operational'))
model('Analytics',demand_fulfilment_percent=n(0,minimum=0,maximum=100),critical_fulfilment_percent=n(0,minimum=0,maximum=100),blocked_conflicts=i(0),confirmed_deliveries=i(0),total_distance_km=n(0,minimum=0),data_mode=e('synthetic','synthetic','operational'))
model('MapData',centres=arr(ref('Centre')),shelters=arr(ref('Shelter')),volunteers=arr(ref('Volunteer')),deliveries=arr(ref('Delivery')))
model('Health',status=e('ok','ok'),contract_version=s('1.0.0'))
model('Error',code=s('CONFLICT'),message=s('Stock or assignment changed; refresh and retry'),request_id=s('trace-demo'))
# method, path, operationId, input schema, output schema (prefix [] for list), roles
OPS=[
('get','/health','health',None,'Health','public'),
('get','/dashboard','dashboard',None,'Dashboard','authenticated'),
('get','/centres','listCentres',None,'[]Centre','authenticated'),
('post','/centres','createCentre','CentreCreate','Centre','admin'),
('get','/shelters','listShelters',None,'[]Shelter','authenticated'),
('post','/shelters','createShelter','ShelterCreate','Shelter','admin,shelter'),
('get','/volunteers','listVolunteers',None,'[]Volunteer','admin'),
('post','/volunteers/apply','applyVolunteer','VolunteerApply','Application','authenticated'),
('get','/volunteer-applications','listApplications',None,'[]Application','admin'),
('post','/volunteer-applications/{id}/review','reviewApplication','Approval','Application','admin'),
('post','/volunteers/{id}/availability','updateAvailability','Availability','Volunteer','admin,volunteer'),
('get','/donations','listDonations',None,'[]Donation','admin,centre,donor'),
('post','/donations','createDonation','DonationCreate','Donation','admin,donor,centre'),
('post','/donations/{id}/verify','verifyDonation','DonationVerify','Donation','admin,centre'),
('get','/requests','listRequests',None,'[]ShelterRequest','admin,shelter'),
('post','/requests','createRequest','RequestCreate','ShelterRequest','admin,shelter'),
('get','/priorities','listPriorities',None,'[]Shelter','admin,shelter'),
('post','/allocations','planAllocation','AllocationInput','AllocationPlan','admin'),
('post','/allocations/approve','approveAllocation','AllocationApprove','AllocationResult','admin'),
('get','/deliveries','listDeliveries',None,'[]Delivery','admin,volunteer,centre,shelter'),
('get','/deliveries/{id}','getDelivery',None,'Delivery','admin,volunteer,centre,shelter'),
('post','/deliveries/{id}/claim','claimDelivery',None,'Delivery','volunteer'),
('post','/deliveries/{id}/start','startPickupJourney',None,'Delivery','volunteer'),
('post','/deliveries/{id}/pickup','confirmPickup','Pickup','Delivery','centre,admin'),
('post','/deliveries/{id}/location','updateLocation','LocationUpdate','Delivery','volunteer'),
('post','/deliveries/{id}/complete','completeDelivery','Completion','Delivery','shelter,admin'),
('post','/deliveries/{id}/emergency','reportEmergency','Emergency','Delivery','volunteer,admin'),
('post','/deliveries/{id}/handover','confirmHandover','Handover','Delivery','admin'),
('post','/deliveries/{id}/cancel','cancelDelivery','Cancel','Delivery','admin,volunteer'),
('get','/map','getMap',None,'MapData','admin'),
('get','/analytics','analytics',None,'Analytics','admin'),
]
def schema(name):
    return {'type':'array','items':schema(name[2:])} if name.startswith('[]') else {'$ref':'#/components/schemas/'+name}
def example(name): return [EX[name[2:]]] if name.startswith('[]') else EX[name]
def content(name): return {'application/json':{'schema':schema(name)}}
api={'openapi':'3.1.0','info':{'title':'Blanket Run API','version':'1.0.0','description':'Frozen starter contract. All operational examples are synthetic.'},'servers':[{'url':'http://localhost:8000/api/v1'}],'security':[{'bearerAuth':[]}],'paths':{},'components':{'schemas':S,'securitySchemes':{'bearerAuth':{'type':'http','scheme':'bearer','bearerFormat':'JWT'}}}}
fixtures={}
for method,path,op,inp,out,roles in OPS:
    spec={'operationId':op,'summary':op,'x-roles':roles.split(','),'responses':{'200':{'description':'Success','content':content(out)}}}
    if roles=='public': spec['security']=[]
    params=[]
    if '{id}' in path: params.append({'name':'id','in':'path','required':True,'schema':{'type':'string','minLength':1}})
    if method=='post': params.append({'name':'Idempotency-Key','in':'header','required':True,'schema':{'type':'string','minLength':1,'maxLength':128}})
    if params: spec['parameters']=params
    if inp: spec['requestBody']={'required':True,'content':content(inp)}
    for code in ['400','401','403','404','409','422','503']:
        spec['responses'][code]={'description':{'400':'Invalid request','401':'Unauthenticated','403':'Forbidden','404':'Not found','409':'Conflict','422':'Validation failed','503':'Dependency unavailable'}[code],'content':content('Error')}
    api['paths'].setdefault(path,{})[method]=spec
    fixtures[op]={'method':method.upper(),'path':path,'request':example(inp) if inp else None,'response':example(out)}
# endpoint-specific happy path examples, not a sequential stateful simulation
for op,state in {'claimDelivery':'reserved','startPickupJourney':'en_route_pickup','confirmPickup':'in_transit','reportEmergency':'handover_pending','confirmHandover':'in_transit','completeDelivery':'delivered','cancelDelivery':'cancelled'}.items():
    fixtures[op]['response']=dict(EX['Delivery'],status=state)
fixtures['completeDelivery']['response']['received_quantity']=30
fixtures['confirmHandover']['response']['volunteer_id']='V002'
fixtures['verifyDonation']['response']=dict(EX['Donation'],status='verified')
fixtures['reviewApplication']['response']=dict(EX['Application'],status='approved')
write('docs/openapi.yaml',yaml.safe_dump(api,sort_keys=False,allow_unicode=True))
write('docs/mock-data/responses.json',dump(fixtures))
write('docs/mock-data/entities.json',dump(EX))
# Type generation from the same schema source
def typ(sc, lang):
    if '$ref' in sc: return sc['$ref'].split('/')[-1]
    if 'enum' in sc: return ('Literal['+', '.join(repr(x) for x in sc['enum'])+']') if lang=='py' else ' | '.join(json.dumps(x) for x in sc['enum'])
    t=sc['type']
    if t=='array': return ('list['+typ(sc['items'],lang)+']') if lang=='py' else 'Array<'+typ(sc['items'],lang)+'>'
    if lang=='ts': return {'integer':'number','number':'number','boolean':'boolean','string':'string'}[t]
    return {'integer':'int','number':'float','boolean':'bool','string':'str'}[t]
py=['"""Generated. Edit scripts/build_blanket_contract.py, not this file."""','from typing import Literal','from datetime import datetime','from pydantic import BaseModel, ConfigDict, Field','','class ContractModel(BaseModel):','    model_config = ConfigDict(extra="forbid", strict=True)','']
ts=['// Generated. Edit scripts/build_blanket_contract.py, not this file.']
for name,sc in S.items():
    py.append('class '+name+'(ContractModel):')
    ts.append('export interface '+name+' {')
    for k,v in sc['properties'].items():
        ptype=typ(v,'py')
        # ISO datetime stays a string in both clients; validate in JSON Schema and service
        if v.get('format')=='date-time': ptype='datetime'
        bounds=', '.join(a+'='+repr(v[b]) for b,a in [('minimum','ge'),('maximum','le'),('minLength','min_length'),('maxLength','max_length')] if b in v)
        py.append('    '+k+': '+ptype+(' = Field('+bounds+')' if bounds else ''))
        ts.append('  '+k+': '+typ(v,'ts')+';')
    py.append('')
    ts.append('}\n')
ts.append('export interface Operations {')
for method,path,op,inp,out,roles in OPS:
    ot=out[2:]+'[]' if out.startswith('[]') else out
    ts.append('  '+op+': { request: '+(inp or 'null')+'; response: '+ot+' };')
ts.append('}')
write('backend/app/contracts/blanket_run.py','\n'.join(py)+'\n')
write('frontend/src/blanket-run-contract/types.ts','\n'.join(ts)+'\n')
write('frontend/src/blanket-run-contract/operations.ts','// Generated contract metadata\nexport const operations = '+json.dumps({op:{'method':m.upper(),'path':'/api/v1'+p} for m,p,op,*_ in OPS},indent=2)+' as const;\n')
write('docs/API_ENDPOINTS.md','# API endpoints (generated)\n\nBase path: /api/v1; 200 success; uniform Error body; all POST operations require Idempotency-Key.\n\n| Method | Path | Operation | Input | Output | Roles |\n|---|---|---|---|---|---|\n'+'\n'.join(f'| {m.upper()} | `{p}` | {op} | {inp or "—"} | {out} | {roles} |' for m,p,op,inp,out,roles in OPS)+'\n')
