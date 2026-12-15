"""Real mobile UI: history state persistence, filtering, colors and owner balance."""
from pathlib import Path
import os, sys, tempfile, threading
from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
tmp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ['DATABASE_URL']='sqlite:///'+str(Path(tmp.name)/'balance.sqlite')
os.environ['ADMIN_PASSWORD']='balance-local-only'
from app import app
server=make_server('127.0.0.1',0,app,threaded=True)
threading.Thread(target=server.serve_forever,daemon=True).start()
BASE='http://127.0.0.1:'+str(server.server_port)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,channel=os.environ.get('BROWSER_CHANNEL') or None)
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE+'/admin/login')
    page.locator('input[name=password]').fill('balance-local-only')
    page.get_by_role('button',name='Ingresar',exact=False).click()
    page.locator('#groups .group').wait_for()
    csrf=page.locator('meta[name=csrf-token]').get_attribute('content')
    def post(path,data):
        r=page.request.post(BASE+'/admin/interno/api'+path,data=data,headers={'X-CSRF-Token':csrf})
        assert r.status==200,r.text()
        return r.json()
    order=post('/orders',dict(customer='Balance QA',date='2026-12-15',groups=[dict(quantity=1,base=dict(product_id='manual',detail='Prueba',unit_price=1000),customize=False,attributes=[],units=[])]))['order']
    post('/orders',dict(customer='Otro cliente',date='2026-11-01',groups=[dict(quantity=1,base=dict(product_id='manual',detail='Prueba',unit_price=2000),customize=False,attributes=[],units=[])]))
    page.get_by_role('button',name='Historial',exact=True).click()
    page.locator('.history-order').first.wait_for()
    page.locator('#history-customer').fill('Balance QA')
    assert page.locator('.history-order').count()==1
    page.locator('#history-number').fill(order['number'])
    page.locator('#history-from').fill('2026-12-01');page.locator('#history-to').fill('2026-12-31')
    assert page.locator('.history-order').count()==1
    page.on('dialog',lambda d:d.accept())
    colors={'presupuesto':'rgb(240, 240, 240)','aprobado':'rgb(220, 233, 255)','en fabricación':'rgb(255, 240, 199)','entregado':'rgb(221, 242, 223)'}
    for status,color in colors.items():
        page.get_by_label('Estado de '+order['number'],exact=True).select_option(status)
        row=page.locator('.history-order[data-status="'+status+'"]')
        row.wait_for()
        assert row.evaluate('(e)=>getComputedStyle(e).backgroundColor')==color
    page.reload();page.get_by_role('button',name='Historial',exact=True).click()
    page.get_by_label('Estado de '+order['number'],exact=True).wait_for()
    assert page.get_by_label('Estado de '+order['number'],exact=True).input_value()=='entregado'
    page.locator('#history-status').select_option('presupuesto')
    assert page.locator('.history-order').count()==1
    assert 'Otro cliente' in page.locator('#history-list').inner_text()
    page.get_by_role('button',name='Balance mensual',exact=True).click()
    page.locator('#balance-indicators article').first.wait_for()
    assert page.locator('#balance-indicators article').count()==8
    assert page.locator('#balance-chart .balance-month').count()==12
    assert page.locator('#balance-chart .balance-bar').evaluate_all('(els)=>els.some(e=>e.getBoundingClientRect().width>0)')
    assert page.locator('body').evaluate('(e)=>e.scrollWidth<=innerWidth')
    page.set_viewport_size({'width':1440,'height':1000})
    assert page.locator('#balance').is_visible()
    partial=post('/orders',dict(customer='Parcial 3 de 10',date='2026-12-15',groups=[dict(quantity=10,base=dict(product_id='manual',detail='Cortina de prueba',unit_price=1000),customize=False,attributes=[],units=[])]))['order']
    page.get_by_role('button',name='Historial',exact=True).click()
    page.locator('#history-customer').fill('Parcial 3 de 10')
    page.locator('#history-list').get_by_role('button',name='Confirmar cortinas',exact=True).click()
    for index in (1,4,9):page.locator('#curtain-confirmations input').nth(index).check()
    page.get_by_role('button',name='Confirmar 3 cortina(s) nueva(s)',exact=True).click()
    page.get_by_text('3 de 10 confirmadas · 7 pendientes de confirmar',exact=True).first.wait_for()
    post('/users',dict(username='parcial',password='local-parcial-123',enabled=True,permissions=['orders','bom','manufacturing']))
    context=browser.new_context(viewport={'width':390,'height':844});worker=context.new_page()
    worker.on('pageerror',lambda e:errors.append(str(e)))
    worker.goto(BASE+'/admin/login');worker.locator('input[name=username]').fill('parcial');worker.locator('input[name=password]').fill('local-parcial-123');worker.get_by_role('button',name='Ingresar',exact=False).click()
    selector=worker.locator('#op-order-selector').get_by_label('Seleccionar presupuesto aprobado',exact=True)
    selector.select_option(partial['id'])
    curtains=worker.locator('#op-order-selector').get_by_label('Seleccionar cortina',exact=True)
    assert curtains.locator('option').evaluate_all('(els)=>els.map(e=>e.value)')==['','2','5','10']
    for index in (2,5,10):
        curtains.select_option(str(index))
        worker.locator('#op-order-list').get_by_label('Realizada',exact=True).check()
        worker.locator('#notice').get_by_text('marcada como realizada.',exact=False).wait_for()
    assert worker.get_by_label('Estado de fabricación',exact=True).input_value()=='listo'
    assert worker.locator('body').evaluate('(e)=>e.scrollWidth<=innerWidth')
    page.reload();page.get_by_role('button',name='Historial',exact=True).click()
    page.locator('#history-customer').fill('Parcial 3 de 10')
    assert page.get_by_label('Estado de '+partial['number'],exact=True).input_value()=='lista para entregar'
    assert '3 de 10 confirmadas · 7 pendientes de confirmar' in page.locator('#history-list').inner_text()
    assert errors==[],errors
    browser.close()
server.shutdown()
from private_store import _engines
for engine in _engines.values():engine.dispose()
tmp.cleanup()
print('PASS: monthly balance, history filters, state colors and reload persistence (mobile/desktop)')
