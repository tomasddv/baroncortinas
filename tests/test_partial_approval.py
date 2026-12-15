from copy import deepcopy
from decimal import Decimal
from io import BytesIO
from openpyxl import load_workbook
from test_internal import client,draft,save,post
from test_upgrade import collaborator,op
from curtain_approval import unit_amounts
from private_store import transaction


def test_ten_curtains_three_confirmed_then_more_without_duplicates(client,monkeypatch):
    monkeypatch.setattr('quoting.now',lambda:'2026-12-15T15:00:00+00:00')
    post(client,'/lots',dict(kind='rollo',material_id='excel-screen',color_id='blanco',length_m=50))
    order=save(client,draft(10));original=deepcopy(order);amounts=unit_amounts(order)
    path='/orders/'+order['id']+'/confirmations'
    def confirm(indices,order):
        r=post(client,path,dict(curtains=indices,revision=order['revision'],confirm=True))
        assert r.status_code==200,r.data
        return r.json['order']
    order=confirm([2,5,10],order)
    assert order['number']==original['number'] and order['units']==original['units']
    assert order['groups']==original['groups'] and order['bom']==original['bom'] and order['total']==original['total']
    assert order['approved_total']==sum(amounts[i] for i in (2,5,10))
    assert order['confirmed_curtains']==[2,5,10]
    assert confirm([2,5,10],order)==order
    with transaction() as state:
        assert len([r for r in state['reservations'] if r['status']=='reservado'])==3
        assert next(iter(state['lots'].values()))['length_m']==50
    staff=collaborator(client,['orders','bom','bom_export','manufacturing','remnants'])
    visible=staff.get('/admin/operativo/api/state').json['orders'][0]
    assert [u['curtain'] for u in visible['units']]==[2,5,10]
    assert set(l['curtain'] for l in visible['bom'])=={2,5,10}
    assert set(visible['curtain_progress'])=={'2','5','10'}
    assert op(staff,'/orders/'+order['id']+'/curtains/1/completion',dict(done=True,revision=0)).status_code==404
    assert staff.get('/admin/operativo/api/orders/'+order['id']+'/bom.xlsx?curtain=1').status_code==404
    book=load_workbook(BytesIO(staff.get('/admin/operativo/api/orders/'+order['id']+'/bom.xlsx').data))
    assert set(row[0] for row in list(book['Cortinas'].values)[1:])=={2,5,10}
    assert staff.post('/admin/interno/api'+path,json={},headers={'X-CSRF-Token':'op-csrf'}).status_code==403
    for index in (2,5,10):assert op(staff,'/orders/'+order['id']+'/curtains/'+str(index)+'/completion',dict(done=True,revision=0)).status_code==200
    order=client.get('/admin/interno/api/orders/'+order['id']).json['order']
    assert order['status']=='lista para entregar'
    summary=client.get('/admin/interno/api/state').json['orders'][0]
    assert summary['confirmed_count']==3 and summary['pending_count']==7
    dec=client.get('/admin/interno/api/balance?year=2026&month=12').json
    assert dec['approved']==1 and dec['sales_total']==order['approved_total']
    assert dec['pending_total']==round(original['total']-order['approved_total'],2)
    monkeypatch.setattr('quoting.now',lambda:'2027-01-02T15:00:00+00:00')
    order=confirm([2,3,5,8,10],order)
    assert order['status']=='en fabricación' and len(order['approval_events'])==2
    jan=client.get('/admin/interno/api/balance?year=2027&month=1').json
    assert jan['approved']==0 and jan['sales_total']==amounts[3]+amounts[8]
    assert client.get('/admin/interno/api/balance?year=2026&month=12').json['sales_total']==dec['sales_total']
    with transaction() as state:assert len([r for r in state['reservations'] if r['status']=='reservado'])==5
    before=deepcopy(order)
    assert post(client,path,dict(curtains=[2],revision=order['revision'],confirm=True)).status_code==400
    assert client.get('/admin/interno/api/orders/'+order['id']).json['order']==before


def test_partial_stock_failure_is_atomic_and_invalid_selection(client):
    post(client,'/lots',dict(kind='rollo',material_id='excel-screen',color_id='blanco',length_m=6))
    order=save(client,draft(10));path='/orders/'+order['id']+'/confirmations'
    result=post(client,path,dict(curtains=[2,5,10],revision=1,confirm=True));assert result.status_code==200
    order=result.json['order']
    with transaction() as state:before=deepcopy(state)
    assert post(client,path,dict(curtains=[1,2,5,10],revision=order['revision'],confirm=True)).status_code==400
    with transaction() as state:assert state==before
    for selection in ([True],[0],[11],[2,2],[]):
        assert post(client,path,dict(curtains=selection,revision=order['revision'],confirm=True)).status_code==400


def test_partial_cent_allocation():
    amounts=unit_amounts(dict(total=.03,units=[dict(unit_price=1) for _ in range(6)]))
    assert all(v>=0 for v in amounts.values())
    assert sum(Decimal(str(v)) for v in amounts.values())==Decimal('.03')
