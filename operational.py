"""Operational boundary. Every response uses positive allowlists, including exports."""
from io import BytesIO
from flask import Blueprint,abort,jsonify,request,render_template,send_file,session
from openpyxl import Workbook
from private_store import transaction
from access import require,allowed,PERMISSIONS,initialize,write_user,public_user
from quoting import available,num,text,now,audit,matches
from inventory import component_available
from curtain_approval import confirmed
bp=Blueprint('operational',__name__,url_prefix='/admin/operativo')
UNIT_KEYS=('group','index','room','quantity','detail','width_cm','height_cm','material','color','tube','side','drop','zocalo','chain','mount','guides','product_id')
BOM_KEYS=('id','curtain','name','quantity','unit','fabric','material_id','color_id','cut_width_cm','cut_height_cm','remnant_id','component_id')
STAGES=('pendiente','en fabricación','listo','entregado')
def select(data,keys):return {k:data[k] for k in keys if k in data}
def approved(s,ident):
    o=s['orders'].get(ident)
    if not o or o.get('archived_at') or o['status'] not in ('aprobado','en fabricación','lista para entregar','entregado'):abort(404)
    return o
def safe_order(o,permissions):
    result=select(o,('id','number','customer','city','date','revision','technical_notes','status','manufacturing_status','manufacturing_revision'))
    selected=set(confirmed(o))
    result['units']=[dict(select(u,UNIT_KEYS),curtain=i+1,system=' · '.join(l['name'] for l in o['bom'] if l['curtain']==i+1 and l['name'].startswith('Sistema'))) for i,u in enumerate(o['units']) if i+1 in selected]
    from production_progress import progress
    result['curtain_progress']={str(i):progress(o,i) for i in selected}
    if permissions['contacts']:result['contact']=o.get('contact','')
    if permissions['bom']:result['bom']=[select(l,BOM_KEYS) for l in o['bom'] if l['curtain'] in selected]
    return result
@bp.before_request
def login():
    if not session.get('admin_auth'):abort(401)
@bp.errorhandler(ValueError)
@bp.errorhandler(KeyError)
@bp.errorhandler(TypeError)
def invalid(e):return jsonify(error=str(e)),400
@bp.get('/')
def dashboard():return render_template('operational.html')
@bp.get('/api/state')
def state():
    from internal import config
    permissions={k:allowed(k) for k in PERMISSIONS}
    with transaction() as s:
        cfg=config(s);result=dict(permissions=permissions,stages=STAGES)
        if permissions['orders']:result['orders']=[safe_order(o,permissions) for o in s['orders'].values() if o['status'] in ('aprobado','en fabricación','lista para entregar','entregado') and not o.get('archived_at')]
        if permissions['stock'] or permissions['remnants'] or permissions['stock_add'] or permissions['remnants_edit']:
            result['materials']=[dict(id=m['id'],name=m['name'],colors=[select(c,('id','name')) for c in m['colors'] if not c.get('deleted')]) for m in cfg['materials'] if not m.get('deleted')]
            result['components']=[select(c,('id','name','unit','category','minimum_qty')) for c in cfg['stock_components'] if not c.get('deleted')]
        result['lots']=[]
        for l in s['lots'].values():
            if not permissions['stock' if l['kind']=='rollo' else 'remnants']:continue
            result['lots'].append(dict(select(l,('id','kind','material_id','color_id','width_cm','length_m','location','origin','minimum_m','revision')),available=available(s,l)))
        result['component_lots']=[dict(select(l,('id','component_id','quantity','unit','location','origin','revision')),available=component_available(s,l)) for l in s.get('component_lots',{}).values()] if permissions['stock'] else []
        result['alerts']=[]
        if permissions['stock']:
            result['alerts']+=[l['id']+' · stock bajo' for l in result['lots'] if l['kind']=='rollo' and l['available']<=l.get('minimum_m',cfg['stock_min_m'])]
            for c in cfg['stock_components']:
                qty=sum(l['available'] for l in result['component_lots'] if l['component_id']==c['id'])
                if c.get('track_stock') and qty<=c.get('minimum_qty',0):result['alerts'].append(c['name']+' · stock bajo')
        return jsonify(result)
@bp.post('/api/lots')
def add_lot():
    data=request.get_json() or {};require('remnants_edit' if data.get('kind')=='retazo' else 'stock_add')
    from internal import create_lot
    create_lot()
    return jsonify(ok=True)
@bp.post('/api/lots/<ident>')
def edit_lot(ident):
    with transaction() as s:
        l=s['lots'].get(ident)
        if not l:abort(404)
        kind=l['kind']
    require('remnants_edit' if kind=='retazo' else 'stock_edit')
    from internal import edit_lot as adjust_lot
    adjust_lot(ident)
    return jsonify(ok=True)
@bp.post('/api/component-lots')
def add_component():
    require('stock_add')
    from internal import component_entry
    component_entry();return jsonify(ok=True)
@bp.post('/api/component-lots/<ident>')
def edit_component(ident):
    require('stock_edit')
    from internal import component_adjust
    component_adjust(ident);return jsonify(ok=True)
@bp.get('/api/orders/<ident>/bom.xlsx')
def export(ident):
    require('orders');require('bom');require('bom_export')
    from quote_exports import safe
    with transaction() as s:
        o=approved(s,ident)
        curtain=None
        if request.args.get('curtain') is not None:
            value=num(request.args['curtain'],'Cortina',1,len(o['units']))
            if value!=int(value):raise ValueError('Cortina inválida')
            curtain=int(value)
            if curtain not in confirmed(o):abort(404)
        book=Workbook();sheet=book.active;sheet.title='Despiece'
        sheet.append(['Pedido',safe(o['number']),'Cliente',safe(o['customer'])])
        keys=['curtain','name','quantity','unit','cut_width_cm','cut_height_cm','remnant_id']
        sheet.append(['Cortina','Material','Cantidad física','Unidad','Ancho corte cm','Alto corte cm','Retazo'])
        for l in o['bom']:
            if l['curtain'] in confirmed(o) and (curtain is None or l['curtain']==curtain):sheet.append([safe(l.get(k,'')) for k in keys])
        from production_progress import progress
        tech=book.create_sheet('Cortinas');tech.append(['Cortina']+list(UNIT_KEYS)+['Realizada','Fecha','Usuario'])
        for i,u in enumerate(o['units'],1):
            if i not in confirmed(o):continue
            if curtain is not None and curtain!=i:continue
            done=progress(o,i)
            tech.append([i]+[safe(u.get(k,'')) for k in UNIT_KEYS]+['Sí' if done['done'] else 'No',done['at'],safe(done['actor'])])
        stream=BytesIO();book.save(stream);stream.seek(0)
        return send_file(stream,as_attachment=True,download_name=o['number']+'-despiece.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
@bp.post('/api/orders/<ident>/manufacturing')
def manufacturing(ident):
    require('orders');require('manufacturing');data=request.get_json() or {}
    if data.get('status') not in STAGES:raise ValueError('Estado de fabricación inválido')
    with transaction() as s:
        o=approved(s,ident)
        if data.get('revision',0)!=o.get('manufacturing_revision',0):abort(409)
        before=o.get('manufacturing_status','pendiente')
        if before==data['status']:return jsonify(ok=True,unchanged=True)
        from production_progress import progress
        if data['status'] in ('listo','entregado') and not all(progress(o,i)['done'] for i in confirmed(o)):
            raise ValueError('Marcá cada cortina como realizada antes de indicar listo o entregado')
        if data['status'] in ('en fabricación','listo','entregado') or o['status'] in ('lista para entregar','entregado'):
            from quoting import transition
            transition(s,o,'entregado' if data['status']=='entregado' else ('lista para entregar' if data['status']=='listo' else 'en fabricación'),session['user'])
        o['manufacturing_status']=data['status'];o['manufacturing_revision']=o.get('manufacturing_revision',0)+1
        audit(s,'estado de fabricación',session['user'],order_id=ident,before=before,after=data['status'])
    return jsonify(ok=True)
@bp.post('/api/orders/<ident>/bom')
def edit_bom(ident):
    abort(403, description='El despiece operativo es solo de consulta')
@bp.get('/api/orders/<ident>/remnants')
def compatible(ident):
    require('orders');require('bom');require('remnants')
    with transaction() as s:
        o=approved(s,ident)
        return jsonify({l['id']:[dict(select(r,('id','width_cm','length_m','location')),available_m=available(s,r)) for r in matches(s,l)] for l in o['bom'] if l.get('fabric') and l['curtain'] in confirmed(o)})


@bp.post('/api/orders/<ident>/curtains/<int:curtain>/completion')
def curtain_completion(ident,curtain):
    require('orders');require('manufacturing')
    from production_progress import progress
    data=request.get_json() or {}
    if not isinstance(data.get('done'),bool):raise ValueError('Indicá si la cortina está realizada')
    with transaction() as s:
        o=approved(s,ident)
        if curtain not in confirmed(o):abort(404)
        current=progress(o,curtain)
        if current['done']==data['done']:return jsonify(progress=current,unchanged=True)
        if data.get('revision')!=current['revision']:abort(409)
        if not data['done'] and data.get('confirm') is not True:
            raise ValueError('Confirmá la reapertura de la cortina realizada')
        value=dict(done=data['done'],revision=current['revision']+1,at=now(),actor=session['user'])
        o.setdefault('curtain_progress',{})[str(curtain)]=value
        if (data['done'] and o['status']=='aprobado') or (not data['done'] and o['status'] in ('lista para entregar','entregado')):
            from quoting import transition
            transition(s,o,'en fabricación',session['user'])
        o['revision']+=1;o['updated_at']=now()
        complete=all(progress(o,i)['done'] for i in confirmed(o))
        if complete and o['status']!='entregado':
            from quoting import transition
            transition(s,o,'lista para entregar',session['user'])
        o['manufacturing_status']='listo' if complete else ('en fabricación' if any(progress(o,i)['done'] for i in confirmed(o)) else 'pendiente')
        o['manufacturing_revision']=o.get('manufacturing_revision',0)+1
        audit(s,'cortina realizada' if data['done'] else 'reabrir cortina realizada',session['user'],order_id=ident,curtain=curtain,before=current,after=value)
        return jsonify(progress=value,unchanged=False)
