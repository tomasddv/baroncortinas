from copy import deepcopy
from io import BytesIO
import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from quoting import commercial_rows,quote_order,defaults,apply_price_choice,money
from storage import load_catalog
from test_internal import client,draft,save


def guided_draft():
    body=draft(3)
    body['groups'][0]['base'].update(guides=True,room='Living')
    second=deepcopy(body['groups'][0]);second['quantity']=2
    second['base'].update(width_cm=120,height_cm=200,material_id='excel-blackout',room='Dormitorio')
    body['groups'].append(second)
    return body


def test_two_groups_three_and_two_curtains_with_separate_guides():
    cfg=defaults(load_catalog());o=quote_order(guided_draft(),cfg);before=deepcopy(o)
    rows=commercial_rows(o)
    assert [r['quantity'] for r in rows]==[3,3,2,2]
    assert 'Grupo 1' in rows[0]['detail'] and 'Grupo 2' in rows[2]['detail']
    assert rows[1]['detail'].startswith('Juego de guías') and rows[3]['detail'].startswith('Juego de guías')
    assert rows[1]['unit_price']==45000 and rows[1]['subtotal']==135000
    assert rows[3]['unit_price']==50000 and rows[3]['subtotal']==100000
    assert rows[1]['width_cm']=='' and rows[1]['height_cm']==180
    assert money(sum(r['subtotal'] for r in rows))==o['subtotal']==o['total']
    assert o==before


@pytest.mark.parametrize('happy,government,discount,mentirita',[(False,False,0,False),(True,False,7,True),(False,True,7,False),(False,True,0,True)])
def test_guide_split_preserves_adjustments_and_display_measurements(happy,government,discount,mentirita):
    cfg=defaults(load_catalog());cfg.update(markup_pct=12.5,tax_pct=21)
    body=guided_draft()|dict(government=government,discount_pct=discount,mentirita=mentirita)
    o=quote_order(body,cfg)
    if happy:apply_price_choice(o,'happy')
    before=deepcopy(o);rows=commercial_rows(o)
    assert money(sum(r['subtotal'] for r in rows))==o['subtotal']
    assert money(sum(r['subtotal'] for r in rows)*(1-discount/100))==o['total']
    assert all(r['unit_price']>=0 for r in rows)
    assert rows[1]['height_cm']==180+(10 if mentirita else 0)
    assert o==before


def test_identical_groups_stay_separate_and_unselected_guides_stay_hidden():
    body=guided_draft();body['groups'][1]['base']=deepcopy(body['groups'][0]['base'])
    cfg=defaults(load_catalog());rows=commercial_rows(quote_order(body,cfg))
    assert [r['quantity'] for r in rows]==[3,3,2,2]
    body['groups'][1]['base']['guides']=False
    rows=commercial_rows(quote_order(body,cfg))
    assert len(rows)==3 and sum(r['quantity'] for r in rows if r['detail'].startswith('Juego de guías'))==3
    cfg['guides_price_m']=0
    rows=commercial_rows(quote_order(body,cfg))
    assert rows[1]['unit_price']==0 and rows[1]['quantity']==3


def test_guides_use_saved_bom_and_handle_historical_sale_amount():
    cfg=defaults(load_catalog());o=quote_order(guided_draft(),cfg)
    original=commercial_rows(o);cfg['guides_price_m']=999999
    assert commercial_rows(o)==original
    for u in o['units']:u.update(unit_price=.01,subtotal=.01)
    o.update(total=.05,subtotal=.05)
    rows=commercial_rows(o)
    assert money(sum(r['subtotal'] for r in rows))==.05
    assert all(r['unit_price']>=0 for r in rows)


def test_guides_shared_by_pdf_and_excel_without_changing_saved_data(client):
    order=save(client,guided_draft()|{'government':True})
    root='/admin/interno/api/orders/'+order['id']
    pdf=PdfReader(BytesIO(client.get(root+'/export/pdf').data))
    text='\n'.join(page.extract_text() for page in pdf.pages)
    assert text.count('Juego de guías')==2
    assert 'TOTAL PRESUPUESTO' in text and 'Transferencia' not in text
    sheet=load_workbook(BytesIO(client.get(root+'/export/xlsx').data)).active
    headers=[c.value for c in sheet[5]]
    detail=headers.index('Detalle');quantity=headers.index('Cant.');subtotal=headers.index('Subtotal')
    rows=list(sheet.iter_rows(min_row=6,max_row=9,values_only=True))
    assert [r[quantity] for r in rows]==[3,3,2,2]
    assert sum('Juego de guías' in str(r[detail]) for r in rows)==2
    assert money(sum(r[subtotal] for r in rows))==order['total']
    assert client.get(root).json['order']==order
