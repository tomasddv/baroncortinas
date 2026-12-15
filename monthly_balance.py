"""Order milestones and commercial sales, independent of cash and inventory."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal

ARGENTINA = timezone(timedelta(hours=-3))
STATUSES = ('presupuesto', 'aprobado', 'en fabricación', 'lista para entregar', 'entregado')
CLOSED = STATUSES[1:]
MILESTONES = {'aprobado': 'first_approved_at', 'en fabricación': 'fabrication_started_at', 'entregado': 'delivered_at'}


def argentina_now():
    return datetime.now(ARGENTINA)


def local_date(value):
    if not value:
        return None
    try:
        date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        # Stored naive timestamps predate this change and were generated in UTC.
        return date.replace(tzinfo=timezone.utc).astimezone(ARGENTINA) if date.tzinfo is None else date.astimezone(ARGENTINA)
    except (ValueError, TypeError):
        return None


def record_status(order, before, after, actor, at=None):
    from quoting import now
    at = at or now()
    if before == after:
        return
    order.setdefault('status_history', []).append(dict(at=at, actor=actor, before=before, after=after))
    if after in CLOSED and not order.get('first_approved_at') and not order.get('historical_approval_unknown'):
        order['first_approved_at'] = at
        order['approved_total'] = order['total']
    key = MILESTONES.get(after)
    if key and key != 'first_approved_at':
        order.setdefault(key, at)


def migrate_history(state):
    """Recover only verifiable audit timestamps; never infer from creation dates."""
    events = {}
    for entry in state.get('audit', []):
        if entry.get('order_id'):
            events.setdefault(entry['order_id'], []).append(entry)
    for order in state['orders'].values():
        history = order.setdefault('status_history', [])
        entries = sorted(events.get(order['id'], []), key=lambda e: e.get('at', ''))
        for entry in entries:
            after = entry.get('after')
            if entry.get('action') == 'estado' and isinstance(after, str) and after in STATUSES and local_date(entry.get('at')):
                history.append(dict(at=entry['at'], actor=entry.get('actor', ''), before=entry.get('before'), after=after))
                key = MILESTONES.get(after)
                if key:
                    order.setdefault(key, entry['at'])
            if entry.get('action') == 'estado de fabricación' and after in ('en fabricación', 'entregado') and local_date(entry.get('at')):
                order.setdefault(MILESTONES[after], entry['at'])
            if entry.get('action') == 'cortina realizada' and local_date(entry.get('at')):
                order.setdefault('fabrication_started_at', entry['at'])
        # Existing completed stages remain visible through the unified workflow.
        stage = order.get('manufacturing_status')
        if order['status'] == 'aprobado' and stage in ('en fabricación', 'listo', 'entregado'):
            order['status'] = 'entregado' if stage == 'entregado' else 'en fabricación'
        if order['status'] in CLOSED and not order.get('first_approved_at'):
            order['historical_approval_unknown'] = True
        if order.get('first_approved_at') and 'approved_total' not in order:
            # Audit snapshots preserve prices after the approval, when available.
            snapshots = [e['after'] for e in entries if isinstance(e.get('after'), dict) and e['after'].get('total') is not None and e.get('at', '') <= order['first_approved_at']]
            if snapshots:
                order['approved_total'] = snapshots[-1]['total']
            elif order['status'] in CLOSED:
                order['approved_total'] = order['total']


def balance(state, year, month):
    orders = [o for o in state['orders'].values() if not o.get('archived_at')]
    def period(order, key, m=month):
        date = local_date(order.get(key))
        return date is not None and (date.year, date.month) == (year, m)
    def total(items, key='total'):
        return float(sum((Decimal(str(o[key])) for o in items if o.get(key) is not None), Decimal(0)).quantize(Decimal('.01')))
    def sales_amount(m):
        amounts=[]
        for order in orders:
            if 'approval_events' in order:
                amounts.extend(e['amount'] for e in order['approval_events'] if period(e,'at',m))
            elif period(order,'first_approved_at',m) and order.get('approved_total') is not None:
                amounts.append(order['approved_total'])
        return float(sum((Decimal(str(v)) for v in amounts),Decimal(0)).quantize(Decimal('.01')))
    from curtain_approval import confirmed,unit_amounts
    def pending_amount(order):
        selected=set(confirmed(order));amounts=unit_amounts(order)
        return sum((Decimal(str(value)) for i,value in amounts.items() if i not in selected),Decimal(0))
    generated = [o for o in orders if period(o, 'created_at')]
    sales = [o for o in orders if period(o, 'first_approved_at')]
    converted = [o for o in generated if o.get('first_approved_at') or o['status'] in CLOSED or o.get('historical_approval_unknown')]
    unknown = [dict(number=o['number'], customer=o['customer']) for o in orders if (o['status'] in CLOSED or o.get('historical_approval_unknown')) and not o.get('first_approved_at')]
    return dict(year=year, month=month, timezone='America/Argentina/Buenos_Aires',
                generated=len(generated), approved=len(sales),
                manufacturing=sum(period(o, 'fabrication_started_at') for o in orders),
                delivered=sum(period(o, 'delivered_at') for o in orders),
                generated_total=total(generated), sales_total=sales_amount(month),
                pending_total=float(sum((pending_amount(o) for o in generated),Decimal(0)).quantize(Decimal('.01'))),
                conversion=round(100*len(converted)/len(generated), 2) if generated else 0,
                historical_without_date=unknown,
                sales_without_amount=[o['number'] for o in sales if o.get('approved_total') is None],
                months=[dict(month=m, generated=total([o for o in orders if period(o, 'created_at', m)]), sales=sales_amount(m)) for m in range(1, 13)])
