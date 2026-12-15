from copy import deepcopy
from datetime import datetime
from test_internal import client, draft, save, post
from test_upgrade import approve, collaborator, op
from private_store import transaction
from monthly_balance import balance, migrate_history, record_status


def test_states_persist_first_milestones_and_no_stock_consumption(client):
    order=approve(client)
    with transaction() as state:
        original=deepcopy({k:state[k] for k in ('lots','component_lots','reservations','movements')})
    first=order['first_approved_at'];amount=order['approved_total']
    for target in ('en fabricación','entregado','aprobado','en fabricación','entregado'):
        result=post(client,'/orders/'+order['id']+'/status',dict(status=target,revision=order['revision'],confirm=True))
        assert result.status_code==200,result.data
        order=result.json['order']
        assert order['first_approved_at']==first and order['approved_total']==amount
    stored=client.get('/admin/interno/api/orders/'+order['id']).json['order']
    assert stored==order
    assert stored['fabrication_started_at'] and stored['delivered_at']
    assert all(e['actor']=='test-owner' and e['at'] for e in stored['status_history'])
    with transaction() as state:
        assert {k:state[k] for k in original}==original
    stale=post(client,'/orders/'+order['id']+'/status',dict(status='aprobado',revision=1,confirm=True))
    assert stale.status_code==409
    duplicate=post(client,'/orders/'+order['id']+'/duplicate',{}).json['order']
    assert duplicate['status']=='presupuesto' and 'first_approved_at' not in duplicate


def test_monthly_sales_date_amount_timezone_and_conversion():
    def order(number,created,total,status='presupuesto',**extra):
        return dict(id=number,number=number,customer='Cliente',created_at=created,total=total,status=status,units=[dict(unit_price=total)],**extra)
    a=order('A','2026-11-30T23:00:00+00:00',100)
    record_status(a,'presupuesto','aprobado','Lucas',at='2026-12-01T02:30:00+00:00')
    a['status']='entregado';a['total']=99999;a['payments']={'Efectivo':100,'Tarjeta':120}
    record_status(a,'aprobado','en fabricación','Lucas',at='2026-12-01T03:00:00+00:00')
    record_status(a,'en fabricación','entregado','Lucas',at='2026-12-10T12:00:00+00:00')
    record_status(a,'presupuesto','aprobado','Lucas',at='2026-12-11T12:00:00+00:00')
    b=order('B','2026-11-20T12:00:00+00:00',200,status='aprobado',first_approved_at='2026-12-02T12:00:00+00:00',approved_total=200)
    c=order('C','2026-12-01T03:00:00+00:00',300)
    d=order('D','2026-12-03T12:00:00+00:00',400,status='aprobado',historical_approval_unknown=True)
    state={'orders':{o['id']:o for o in (a,b,c,d)}}
    nov=balance(state,2026,11);dec=balance(state,2026,12)
    assert nov['generated']==2 and nov['approved']==1 and nov['sales_total']==100
    assert nov['conversion']==100
    assert dec['generated']==2 and dec['approved']==1 and dec['sales_total']==200
    assert dec['manufacturing']==1 and dec['delivered']==1
    assert dec['pending_total']==300 and dec['conversion']==50
    assert len(dec['historical_without_date'])==1
    assert dec['months'][10]['sales']==100 and dec['months'][11]['sales']==200


def test_historical_migration_only_real_events_and_preserves_data():
    orders={k:dict(id=k,number=k,customer='Cliente',status='aprobado',total=123,units=[],bom=[]) for k in ('known','unknown')}
    state=dict(orders=orders,audit=[dict(order_id='known',action='guardar pedido',at='2026-10-01T10:00:00+00:00',after=dict(total=100)),dict(order_id='known',action='estado',before='presupuesto',after='aprobado',actor='Lucas',at='2026-11-01T10:00:00+00:00')])
    migrate_history(state)
    assert orders['known']['first_approved_at']=='2026-11-01T10:00:00+00:00'
    assert orders['known']['approved_total']==100
    assert 'first_approved_at' not in orders['unknown']
    record_status(orders['unknown'],'aprobado','en fabricación','Lucas')
    assert 'first_approved_at' not in orders['unknown']
    assert orders['unknown']['total']==123


def test_collaborator_permissions_balance_and_all_closed_states(client):
    order=approve(client);pending=save(client,draft(1))
    staff=collaborator(client,['orders','bom'])
    assert staff.get('/admin/interno/api/balance').status_code==403
    assert op(staff,'/orders/'+order['id']+'/manufacturing',dict(status='en fabricación',revision=0)).status_code==403
    staff=collaborator(client,['orders','bom','manufacturing'])
    assert op(staff,'/orders/'+order['id']+'/manufacturing',dict(status='aprobado',revision=0)).status_code==400
    assert op(staff,'/orders/'+pending['id']+'/manufacturing',dict(status='en fabricación',revision=0)).status_code==404
    for status in ('aprobado','en fabricación','entregado'):
        if status!=order['status']:
            order=post(client,'/orders/'+order['id']+'/status',dict(status=status,revision=order['revision'],confirm=True)).json['order']
        data=staff.get('/admin/operativo/api/state').json
        assert len(data['orders'])==1 and data['orders'][0]['status']==status
        assert not {'total','approved_total','payments','price_snapshot','status_history'}.intersection(data['orders'][0])
    result=client.get('/admin/interno/api/balance?year=2026&month=12')
    assert result.status_code==200
    assert client.get('/admin/interno/api/balance?month=13').status_code==400
    assert client.get('/admin/interno/api/balance?year=bad').status_code==400


def test_ready_sync_completion_reopen_and_existing_orders(client):
    order=approve(client)
    staff=collaborator(client,['orders','manufacturing'])
    path='/orders/'+order['id']+'/curtains/1/completion'
    with transaction() as state:
        stock=deepcopy({k:state[k] for k in ('lots','component_lots','reservations','movements')})
    assert op(staff,path,dict(done=True,revision=0)).status_code==200
    stored=client.get('/admin/interno/api/orders/'+order['id']).json['order']
    assert stored['status']=='lista para entregar' and stored['manufacturing_status']=='listo'
    assert stored['first_approved_at']==order['first_approved_at']
    assert stored['approved_total']==order['approved_total']
    assert staff.get('/admin/operativo/api/state').json['orders'][0]['status']=='lista para entregar'
    assert op(staff,path,dict(done=False,revision=1,confirm=True)).status_code==200
    reopened=client.get('/admin/interno/api/orders/'+order['id']).json['order']
    assert reopened['status']=='en fabricación'
    assert post(client,'/orders/'+order['id']+'/status',dict(status='lista para entregar',revision=reopened['revision'],confirm=True)).status_code==400
    assert op(staff,path,dict(done=True,revision=2)).status_code==200
    with transaction() as state:
        assert {k:state[k] for k in stock}==stock
        state['orders'][order['id']]['status']='en fabricación'
        state.pop('workflow_ready_v1')
    with transaction() as state:
        assert state['orders'][order['id']]['status']=='lista para entregar'
        assert {k:state[k] for k in stock}==stock
