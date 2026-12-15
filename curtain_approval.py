"""Incremental customer approval under one quote number and frozen prices."""
from decimal import Decimal, ROUND_HALF_UP
from copy import deepcopy


def confirmed(order):
    return order.get('confirmed_curtains', list(range(1,len(order['units'])+1)) if order['status']!='presupuesto' else [])


def summary(order):
    count=len(confirmed(order));total=len(order['units'])
    return dict(confirmed_count=count,curtain_count=total,pending_count=total-count)


def unit_amounts(order):
    weights=[Decimal(str(u['unit_price'])) for u in order['units']]
    total=Decimal(str(order['total']));weight=sum(weights)
    amounts=[];running=Decimal(0);allocated=Decimal(0)
    for w in weights:
        running+=w
        cumulative=(total*running/weight if weight else total*(len(amounts)+1)/max(1,len(weights))).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        amounts.append(cumulative-allocated);allocated=cumulative
    return {i:float(amount) for i,amount in enumerate(amounts,1)}


def confirm_units(state,order,selected,actor):
    from quoting import transition,reserve,now,audit
    if not isinstance(selected,list) or not selected or any(type(i) is not int or not 1<=i<=len(order['units']) for i in selected) or len(selected)!=len(set(selected)):
        raise ValueError('Seleccioná las cortinas a confirmar')
    selected=sorted(selected);before=confirmed(order)
    if not set(before)<=set(selected):
        raise ValueError('Las cortinas ya confirmadas se conservan. Para liberar el pedido, volvé a Presupuesto.')
    if selected==before:return False
    old=deepcopy(order);had_sale=bool(order.get('first_approved_at') or order.get('historical_approval_unknown'))
    ever=set(order.get('ever_confirmed_curtains',range(1,len(order['units'])+1) if had_sale else []))
    new_sales=[i for i in selected if i not in ever]
    amounts=unit_amounts(order);at=now()
    order['confirmed_curtains']=selected
    order['partial_approval']=order.get('partial_approval',False) or len(selected)<len(order['units'])
    if order['status']=='presupuesto':
        transition(state,order,'aprobado',actor)
    else:
        reserve(state,order,actor)
        if order['status'] in ('lista para entregar','entregado'):
            transition(state,order,'en fabricación',actor)
        else:
            order['revision']+=1;order['updated_at']=at
    if new_sales:
        events=order.setdefault('approval_events',[])
        amount=float(sum((Decimal(str(amounts[i])) for i in new_sales),Decimal(0)))
        events.append(dict(at=at,actor=actor,curtains=new_sales,amount=amount))
        order['approved_total']=float(sum((Decimal(str(e['amount'])) for e in events),Decimal(0)))
    order['ever_confirmed_curtains']=sorted(ever|set(selected))
    audit(state,'confirmar cortinas',actor,order_id=order['id'],curtains=selected,before=old,after=order)
    return True
