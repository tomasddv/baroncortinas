'use strict';
const $=s=>document.querySelector(s), API='/admin/interno/api';
let state, order=null, groups=[], currentTab='quote', dirty=false, configOriginal;
const fmt=n=>new Intl.NumberFormat('es-AR',{style:'currency',currency:'ARS'}).format(n);
const attrs={product_id:'Modelo / producto',material_id:'Tela',color_id:'Color',side:'Mando',drop:'Caída',tube:'Caño',room:'Ambiente'};
const clone=v=>structuredClone(v);
function el(tag,props={},children=[]){const e=document.createElement(tag);for(const [k,v] of Object.entries(props)){if(k.startsWith('on'))e.addEventListener(k.slice(2),v);else if(k==='text')e.textContent=v;else if(k==='class')e.className=v;else if(k in e)e[k]=v;else e.setAttribute(k,v);}for(const c of children)e.append(c);return e;}
function notice(message,error=false){const n=$('#notice');n.className='notice'+(error?' error':'');n.textContent=message;}
async function api(path,method='GET',data){const r=await fetch(API+path,{method,headers:{'Content-Type':'application/json','X-CSRF-Token':$('meta[name="csrf-token"]').content},body:data===undefined?undefined:JSON.stringify(data)});let value;try{value=await r.json();}catch{throw Error(r.status===409?'Otro usuario modificó el registro. Recargá antes de guardar.':'No se pudo completar la operación ('+r.status+'). Revisá el acceso o la conexión.');}if(!r.ok)throw Error(value.error||'No se pudo completar la operación');return value;}
function task(fn){return async e=>{e?.preventDefault?.();try{await fn(e);}catch(err){notice(err.message,true);}};}
function field(label,value,change,options=null,type='text',extra={}){let input;if(options){input=el('select');for(const [v,t] of options)input.append(el('option',{value:v,text:t}));input.value=value??'';input.addEventListener('change',()=>change(input.value));}else{input=el('input',{type,value:value??'',...extra,oninput:()=>change(type==='number'?(input.value===''?'':Number(input.value)):input.value)});}input.setAttribute('aria-label',label);return el('label',{},[document.createTextNode(label),input]);}
function check(label,checked,change){const input=el('input',{type:'checkbox',checked,onchange:()=>change(input)});return el('label',{class:'check'},[input,document.createTextNode(label)]);}
function mark(){dirty=true;$('#totals').replaceChildren(el('p',{text:'Hay cambios sin calcular o guardar.'}));}
function material(id){return state.config.materials.find(m=>m.id===id);}
function colorOptions(id){return (material(id)?.colors||[]).filter(c=>!c.deleted).map(c=>[c.id,c.name]);}
function choiceField(key,base,changed){let options=null,type='text',label=attrs[key]||key;
 if(key==='product_id')options=state.config.products.filter(p=>p.active!==false&&!p.deleted).map(p=>[p.id,p.name]).concat([['manual','Artículo personalizado / Carga manual']]);
 if(key==='material_id')options=state.config.materials.filter(m=>m.active!==false&&!m.deleted&&m.colors.some(c=>!c.deleted)&&(state.config.products.find(p=>p.id===(base?.product_id||'roller'))?.calculation!=='roller'||['sunscreen','blackout','traslucida'].includes(m.family))).map(m=>[m.id,m.name]);
 if(key==='color_id')options=colorOptions(base.material_id);
 if(key==='tube')options=Object.keys(state.config.tubes).map(t=>[t,t+' mm']);
 if(key==='side')options=['Derecha','Izquierda'].map(x=>[x,x]);
 if(key==='drop')options=['Detrás','Delante'].map(x=>[x,x]);
 if(key==='width_cm'||key==='height_cm'){type='number';label=key==='width_cm'?'Ancho final (cm)':'Alto final (cm)';}
 return field(label,key==='product_id'?(base[key]||'roller'):base[key],v=>{base[key]=v;if(key==='product_id'&&v==='manual'){base.width_cm='';base.height_cm='';base.detail='';base.unit_price=0;}if(key==='material_id'&&!colorOptions(v).some(c=>c[0]===base.color_id))base.color_id=colorOptions(v)[0]?.[0]||'';mark();changed(key);},options,type,{step:'any'});}
function newGroup(){const product=state.config.products.find(p=>p.active!==false&&!p.deleted);const m=state.config.materials.find(m=>m.active!==false&&!m.deleted&&m.colors.some(c=>!c.deleted)&&(product?.calculation!=='roller'||['sunscreen','blackout','traslucida'].includes(m.family)));return {quantity:1,customize:false,attributes:[],units:[],base:{product_id:product?.id||'roller',material_id:m?.id,color_id:m?.colors.find(c=>!c.deleted)?.id,width_cm:150,height_cm:180,tube:'32',side:'Derecha',drop:'Detrás',room:'',guides:false,zocalo:'',chain:'',mount:''}};}
function renderGroups(){const root=$('#groups');root.replaceChildren();groups.forEach((g,gi)=>{
 const card=el('article',{class:'card group'}),top=el('div',{class:'section-head'},[el('h3',{text:'Grupo '+(gi+1)}),el('button',{type:'button',class:'danger',text:'Quitar grupo',onclick:()=>{if(confirm('¿Quitar este grupo y sus unidades?')){groups.splice(gi,1);mark();renderGroups();}}})]);card.append(top);
 const grid=el('div',{class:'grid'});grid.append(field('Cantidad',g.quantity,v=>{if(!Number.isInteger(v)||v<1||v>100)return; if(v<g.quantity&&!confirm('¿Reducir la cantidad y descartar las excepciones de las unidades eliminadas?')){renderGroups();return;}g.quantity=v;g.units.length=Math.min(g.units.length,v);mark();renderGroups();},null,'number',{min:1,max:100,step:1}));
 top.append(el('button',{type:'button',class:'secondary',text:'Duplicar renglón',onclick:()=>{groups.splice(gi+1,0,clone(g));mark();renderGroups();}}));
 if(g.base.product_id==='manual'){g.customize=false;g.attributes=[];g.units=[];
    grid.append(choiceField('product_id',g.base,()=>{mark();renderGroups();}));
    for(const[k,label,type]of [['room','Ambiente','text'],['detail','Detalle del artículo','text'],['width_cm','Ancho (opcional) cm','number'],['height_cm','Alto (opcional) cm','number'],['material','Tela (opcional)','text'],['color','Color (opcional)','text'],['unit_price','Precio unitario','number']])grid.append(field(label,g.base[k],v=>{g.base[k]=v;mark();if(k==='unit_price')subtotal.textContent=fmt(g.quantity*v);},null,type,{min:0,step:'any',required:['detail','unit_price'].includes(k)}));
    const subtotal=el('p',{text:fmt(g.quantity*(g.base.unit_price||0))});card.append(grid,el('p',{text:'Subtotal del artículo'}),subtotal);root.append(card);return;
 }
 const model=state.config.products.find(p=>p.id===(g.base.product_id||'roller'));const keys=['product_id','room','width_cm','height_cm',...(model?.requires_fabric===false?[]:['material_id','color_id']),...(model?.calculation==='roller'?['side','drop','tube']:[])];for(const k of keys)grid.append(choiceField(k,g.base,key=>{if(key==='material_id'||key==='product_id')renderGroups();}));
 if(model?.calculation==='roller')for(const [k,label] of [['zocalo','Zócalo'],['chain','Cadena'],['mount','Soportes']])grid.append(field(label,g.base[k]||'',v=>{g.base[k]=v;mark();},[['','Incluido en sistema / sin adicional'],...Object.keys(state.config.extras[k]).map(x=>[x,x])]));
 if(model?.calculation==='roller')grid.append(check('Agregar guías',g.base.guides,c=>{g.base.guides=c.checked;mark();}));card.append(grid);
 card.append(el('hr'),check('Personalizar unidades de este grupo',g.customize,c=>{if(!c.checked&&g.attributes.length&&!confirm('¿Restablecer la configuración uniforme? Se eliminarán todas las excepciones de este grupo.')){c.checked=true;return;}g.customize=c.checked;if(!c.checked){g.attributes=[];g.units=[];}mark();renderGroups();}));
 if(g.customize){const box=el('div',{class:'attributes'},[el('p',{text:'¿Qué querés personalizar? Los demás campos heredan la configuración base.'})]),checks=el('div',{class:'checks'});
 for(const [key,label]of Object.entries(attrs).filter(([key])=>key!=='product_id'&&(model?.calculation==='roller'||!['tube','side','drop'].includes(key))&&(model?.requires_fabric!==false||!['material_id','color_id'].includes(key))))checks.append(check(label,g.attributes.includes(key),c=>{if(!c.checked&&g.units.some(u=>Object.hasOwn(u,key))&&!confirm('¿Descartar las excepciones de '+label+' y heredar la base?')){c.checked=true;return;}g.attributes=c.checked?[...g.attributes,key]:g.attributes.filter(x=>x!==key);if(!c.checked)g.units.forEach(u=>delete u[key]);mark();renderGroups();}));box.append(checks);
 if(g.attributes.length)for(let i=0;i<g.quantity;i++){g.units[i]??={};const row=el('div',{class:'unit'},[el('h4',{text:'Cortina '+(i+1)})]),fields=el('div',{class:'grid'});for(const k of g.attributes){const effective={...g.base,...Object.fromEntries(g.attributes.filter(x=>Object.hasOwn(g.units[i],x)).map(x=>[x,g.units[i][x]]))};fields.append(choiceField(k,effective,key=>{g.units[i][key]=effective[key];if(key==='material_id'&&g.attributes.includes('color_id'))g.units[i].color_id=effective.color_id;if(key==='material_id')renderGroups();}));}row.append(fields);box.append(row);}card.append(box);}
 root.append(card);
 });}
function payload(){return {...Object.fromEntries(new FormData($('#order-form'))),groups:clone(groups),mentirita:$('#mentirita').checked,government:$('#government').checked,...(order?{id:order.id,revision:order.revision}:{} )};}
function renderTotals(result){const o=result.order;const root=$('#totals');root.replaceChildren(el('span',{class:'eyebrow',text:'TOTAL DEL PEDIDO'}),el('div',{class:'total',text:fmt(o.total)}),el('p',{text:o.units.length+' cortinas · descuento '+o.discount_pct+'%'}));for(const [k,v]of Object.entries(o.payments))root.append(el('p',{text:k+': '+fmt(v)}));for(const w of result.warnings||[])root.append(el('div',{class:'warning',text:w}));if(!o.price_snapshot.confirmed)root.append(el('div',{class:'warning',text:o.price_snapshot.note}));}
function applyOrder(result){order=result.order;groups=clone(order.groups);dirty=false;$('#order-form').elements.reprice.checked=false;for(const key of ['customer','city','date','valid_until','notes','discount_pct','contact','technical_notes'])$('#order-form').elements[key].value=order[key]??'';$('#order-title').textContent=order.number;$('#order-status').textContent=order.status;$('#workflow').hidden=false;$('#status-select').value=order.status;$('#mentirita').checked=order.mentirita===true;$('#government').checked=order.government===true;updateGovernment();updateStatusControls();renderConfirmations();renderApprovedOrders();renderGroups();renderTotals(result);renderBom();renderClient(result.rows);$('#audit').replaceChildren(...(result.audit||[]).map(a=>el('p',{text:a.at+' · '+a.actor+' · '+a.action})));}
async function refresh(){state=await api('/state');if(currentTab==='users'&&typeof renderUsers==='function')await renderUsers();renderHistory();renderLots();renderComponentStock();renderSettings();renderColumnOptions();renderApprovedOrders();}
async function openOrder(id){if(dirty&&!confirm('¿Descartar los cambios sin guardar?'))return;applyOrder(await api('/orders/'+id));showTab('quote');notice('Pedido cargado. Se conservan sus precios guardados.');}
function resetOrder(){if(dirty&&!confirm('¿Descartar cambios sin guardar?'))return;order=null;$('#mentirita').checked=false;groups=[newGroup()];$('#order-form').reset();updateGovernment();const date=new Date().toLocaleDateString('en-CA');$('#order-form').elements.date.value=/^\d{4}-/.test(date)?date:new Date().toISOString().slice(0,10);$('#order-title').textContent='Nuevo presupuesto';$('#order-status').textContent='presupuesto';$('#workflow').hidden=true;dirty=false;renderGroups();$('#totals').replaceChildren(el('p',{text:'Cargá las medidas y calculá el pedido.'}));showTab('quote');}
function showTab(tab){currentTab=tab;for(const s of document.querySelectorAll('.tab'))s.hidden=s.id!==tab;for(const b of document.querySelectorAll('[data-tab]'))b.classList.toggle('active',b.dataset.tab===tab);if(tab==='bom'){renderBom();task(refresh)();}if(tab==='history')task(refresh)();if(tab==='balance')task(renderBalance)();if(tab==='users'&&typeof renderUsers==='function')task(renderUsers)();if(tab==='client')renderClient();}
function requireSaved(){if(!order)throw Error('Guardá un presupuesto primero.');if(dirty)throw Error('Guardá los cambios del cotizador antes de continuar.');}
function addBomLine(curtain){requireSaved();order.bom.push({id:'new-'+Date.now(),curtain,name:'Nuevo insumo',quantity:1,unit:'unidad',unit_cost:0,subtotal:0});renderBom();}
function renderBom(){
 const root=$('#bom-content');$('#find-remnants').checked=false;$('#remnant-results').hidden=true;$('#remnant-results').replaceChildren();root.replaceChildren();
 if(!order){root.append(el('p',{text:'Seleccioná un presupuesto aprobado del listado para ver su despiece.'}));$('#save-bom').disabled=true;$('#find-remnants').disabled=true;$('#bom-export').removeAttribute('href');return;}
 $('#bom-export').href=API+'/orders/'+order.id+'/export/bom';$('#save-bom').disabled=order.status!=='presupuesto';$('#find-remnants').disabled=order.status!=='presupuesto';root.append(el('h3',{text:'Despiece · '+order.number+' · '+order.customer}),el('p',{class:'muted',text:order.status!=='presupuesto'?'Pedido confirmado. Para editar, volvé a Presupuesto desde Cotizador.':'Borrador en edición. Aparecerá en el listado al aprobarlo.'}));
 order.units.forEach((unit,index)=>{
  const curtain=index+1,lines=order.bom.filter(l=>Number(l.curtain)===curtain);
  const card=el('article',{class:'card bom-curtain','data-curtain':curtain});
  card.append(el('div',{class:'section-head'},[el('div',{},[el('h3',{text:'Cortina '+curtain+(unit.room?' · '+unit.room:'')}),el('p',{class:'muted',text:unit.width_cm+' × '+unit.height_cm+' cm · '+unit.material+' · '+unit.color})]),el('button',{class:'secondary',text:'＋ Agregar insumo',onclick:task(()=>addBomLine(curtain))})]));
  const total=el('strong',{class:'bom-total'});
  const cost=l=>Number(l.fabric?l.billable_quantity:l.quantity)*Number(l.unit_cost);
  const updateTotal=()=>{total.textContent='Costo de esta cortina: '+fmt(lines.reduce((sum,l)=>sum+Math.round(cost(l)*100)/100,0));};
  lines.forEach(l=>{
   const row=el('div',{class:'bom-line','data-line-id':l.id}),grid=el('div',{class:'bom-line-grid'}),subtotal=el('strong');
   const update=()=>{subtotal.textContent=fmt(cost(l));updateTotal();};
   const stockChoice=field('Artículo de stock',l.component_id||'',v=>{if(v){const c=state.config.stock_components.find(c=>c.id===v);Object.assign(l,{component_id:c.id,name:c.name,unit:c.unit,unit_cost:c.unit_cost});}else delete l.component_id;renderBom();},[['','Sin vínculo de stock'],...state.config.stock_components.filter(c=>c.active!==false&&!c.deleted).map(c=>[c.id,c.name])]);if(!l.fabric)row.append(stockChoice);for(const [key,label,type]of [['name','Insumo','text'],['quantity','Cantidad física','number'],['unit','Unidad','text'],['unit_cost','Costo unitario','number']])grid.append(field(label,l[key],v=>{l[key]=v;update();},null,type,{step:'any',min:0}));
   grid.append(el('div',{class:'bom-subtotal'},[el('span',{text:'Subtotal'}),subtotal]));
   if(!l.fabric)grid.append(el('button',{text:'Quitar',class:'danger','aria-label':'Quitar '+l.name+' de cortina '+curtain,onclick:()=>{order.bom=order.bom.filter(x=>x!==l);renderBom();}}));
   row.append(grid);
   if(l.fabric){
    const cuts=el('div',{class:'bom-cut-grid'});
    for(const [key,label]of [['cut_width_cm','Ancho de corte cm'],['cut_height_cm','Alto de corte cm']])cuts.append(field(label,l[key],v=>l[key]=v,null,'number',{step:'any'}));
    cuts.append(el('p',{class:'muted',text:'Tela para reservas · Facturable: '+l.billable_quantity+' '+l.price_unit+(l.remnant_id?' · Retazo: '+l.remnant_id:'')}));
    row.append(cuts);
   }
   update();card.append(row);
  });
  updateTotal();card.append(total);if(order.status!=='presupuesto')card.querySelectorAll('input,select,button').forEach(control=>control.disabled=true);root.append(card);
 });
}
async function archiveOrder(saved){
 const current=order?.id===saved.id;
 if(!confirm('¿Eliminar '+saved.number+'? Quedará en la papelera para recuperarlo. Se liberarán sus reservas de materiales.'+(current&&dirty?' También se descartarán los cambios sin guardar de este presupuesto.':'')))return;
 await api('/orders/'+saved.id+'/archive','POST',{revision:saved.revision,confirm:true});
 if(current){dirty=false;resetOrder();showTab('history');}
 await refresh();notice('Presupuesto eliminado. Podés recuperarlo desde Papelera.');
}
async function restoreOrder(saved){
 if(!confirm('¿Recuperar '+saved.number+' como Presupuesto? Para reservar materiales deberás aprobarlo nuevamente.'))return;
 await api('/orders/'+saved.id+'/restore','POST',{revision:saved.revision,confirm:true});
 await refresh();notice('Presupuesto recuperado. Conserva sus precios y cortinas realizadas; requiere una nueva aprobación.');
}
function renderHistory(){
 if(!state)return;
 const trash=$('#history-trash').checked,q=$('#history-search').value.toLowerCase();
 const rows=(trash?state.archived_orders||[]:state.orders).filter(o=>historyMatches(o,q)).sort((a,b)=>b.number.localeCompare(a.number));
 $('#history-list').replaceChildren(...rows.map(o=>el('div',{class:'list-row history-order','data-status':o.status},[
 el('div',{},[el('strong',{text:o.number+' · '+o.customer}),el('p',{text:o.city+' · '+(trash?'Eliminado':o.status)+' · '+fmt(o.total)}),el('p',{text:confirmationText(o)})]),
 el('div',{class:'history-row-actions'},trash?[el('button',{text:'Restaurar',onclick:task(()=>restoreOrder(o))})]:[
 historyStatus(o),el('button',{text:'Confirmar cortinas',class:'secondary',onclick:task(async()=>{await openOrder(o.id);$('#curtain-confirmations').scrollIntoView({block:'start'});})}),el('button',{text:'Abrir',class:'secondary',onclick:task(()=>openOrder(o.id))}),
 el('button',{text:'Presupuesto cliente',onclick:()=>showHistoryExport(o)}),
 el('button',{text:'Eliminar',class:'danger',onclick:task(()=>archiveOrder(o))})])])));
 if(!rows.length)$('#history-list').append(el('p',{text:trash?'La papelera está vacía.':'No hay presupuestos que coincidan.'}));
}
const orderStatuses=[['presupuesto','Presupuesto'],['aprobado','Aprobado'],['en fabricación','En fabricación'],['lista para entregar','Lista para entregar'],['entregado','Entregado']];
function confirmationCounts(o){
 const total=o.curtain_count??o.units?.length??0;
 const count=o.confirmed_count??o.confirmed_curtains?.length??(o.status==='presupuesto'?0:total);
 return {curtain_count:total,confirmed_count:count,pending_count:total-count};
}
function confirmationText(o){const c=confirmationCounts(o);return c.confirmed_count+' de '+c.curtain_count+' confirmadas · '+c.pending_count+' pendientes de confirmar';}
function renderConfirmations(){
 const root=$('#curtain-confirmations');root.replaceChildren();if(!order)return;
 const previous=order.confirmed_curtains??(order.status==='presupuesto'?[]:order.units.map((_,i)=>i+1)),selected=new Set(previous);
 root.append(el('h3',{text:'Confirmación del cliente por cortina'}),el('p',{text:confirmationText(order)}),el('p',{text:'Seleccioná únicamente las cortinas que el cliente confirmó. Las demás conservan sus precios y quedan pendientes en este mismo presupuesto.'}));
 const list=el('div',{class:'confirmation-list'}),button=el('button',{type:'button',text:'Confirmar selección',disabled:true});
 const update=()=>{button.disabled=selected.size<=previous.length;button.textContent='Confirmar '+(selected.size-previous.length)+' cortina(s) nueva(s)';};
 order.units.forEach((u,i)=>{const id=i+1,label=check('Cortina '+id+' · '+(u.room||'Sin ambiente')+' · '+(u.material||u.detail)+' · '+u.width_cm+' × '+u.height_cm+' cm'+(previous.includes(id)?' · Confirmada':''),selected.has(id),input=>{if(input.checked)selected.add(id);else selected.delete(id);update();});label.querySelector('input').disabled=previous.includes(id);list.append(label);});
 button.addEventListener('click',task(async()=>{requireSaved();if(!confirm('¿Confirmar las '+(selected.size-previous.length)+' cortinas seleccionadas? Solo estas se habilitan para fabricación.'))return;button.disabled=true;try{applyOrder(await api('/orders/'+order.id+'/confirmations','POST',{curtains:[...selected],revision:order.revision,confirm:true}));rememberSavedOrder();notice('Confirmaciones guardadas. '+confirmationText(order));}finally{button.disabled=false;}}));
 root.append(list,button);update();
}
function historyMatches(o,q){
 const date=o.date||'',from=$('#history-from').value,to=$('#history-to').value;
 return [o.number,o.customer,o.city,o.status].join(' ').toLowerCase().includes(q)&&
 (!$('#history-status').value||o.status===$('#history-status').value)&&
 (o.customer||'').toLowerCase().includes($('#history-customer').value.toLowerCase())&&
 (o.number||'').toLowerCase().includes($('#history-number').value.toLowerCase())&&
 (!from||date>=from)&&(!to||date<=to);
}
function historyStatus(o){
 const label=field('Estado de '+o.number,o.status,()=>{},orderStatuses),select=label.querySelector('select');
 select.addEventListener('change',task(async()=>{select.disabled=true;try{await changeOrderStatus(o,select.value);}finally{select.disabled=false;select.value=o.status;}}));
 const history=o.status_history||[];
 if(history.length){const last=history[history.length-1];label.append(el('small',{text:new Date(last.at).toLocaleString('es-AR',{timeZone:'America/Argentina/Buenos_Aires'})+' · '+last.actor}));}
 return label;
}
async function changeOrderStatus(saved,target){
 if(saved.status===target)return;
 if(order?.id===saved.id&&dirty)throw Error('Guardá los cambios del cotizador antes de cambiar el estado.');
 if(!confirm('¿Cambiar '+saved.number+' a '+target+'? No se descuenta stock físico.')){renderHistory();return;}
 const result=await api('/orders/'+saved.id+'/status','POST',{status:target,revision:saved.revision,confirm:true});
 Object.assign(saved,result.order,confirmationCounts(result.order));
 state.orders=state.orders.map(o=>o.id===saved.id?{...o,...result.order,...confirmationCounts(result.order)}:o);
 if(order?.id===saved.id)applyOrder(result);
 renderHistory();renderApprovedOrders();notice('Estado guardado.');
}
let balanceRequest=0;
async function renderBalance(){
 const request=++balanceRequest,year=$('#balance-year').value,month=$('#balance-month').value;
 const data=await api('/balance?year='+year+'&month='+month);if(request!==balanceRequest)return;
 const indicators=[['Presupuestos generados',data.generated],['Aprobados durante el mes',data.approved],['Ingresaron en fabricación',data.manufacturing],['Entregados',data.delivered],['Importe generado',fmt(data.generated_total)],['Ventas cerradas',fmt(data.sales_total)],['Importe pendiente del mes',fmt(data.pending_total)],['Conversión de presupuestos del mes',data.conversion+'%']];
 $('#balance-indicators').replaceChildren(...indicators.map(([label,value])=>el('article',{class:'card'},[el('p',{text:label}),el('strong',{text:value})])));
 const max=Math.max(1,...data.months.flatMap(m=>[m.generated,m.sales]));
 $('#balance-chart').replaceChildren(...data.months.map(m=>{const row=el('div',{class:'balance-month'},[el('strong',{text:new Date(2000,m.month-1,1).toLocaleDateString('es-AR',{month:'short'})})]);for(const [key,label]of [['generated','Generados'],['sales','Ventas cerradas']]){const bar=el('div',{class:'balance-bar '+key,title:label+': '+fmt(m[key]),'aria-label':label+': '+fmt(m[key])});bar.style.width=Math.max(0,m[key]/max*100)+'%';row.append(el('div',{class:'balance-track'},[bar]),el('small',{text:label+': '+fmt(m[key])}));}return row;}));
 const historical=$('#balance-historical');historical.replaceChildren(el('h3',{text:'Registros sin fecha histórica de aprobación: '+data.historical_without_date.length}),el('p',{text:'No se asignan a un mes de venta. Los registros eliminados se excluyen del balance.'}));
 if(data.historical_without_date.length)historical.append(el('ul',{},data.historical_without_date.map(o=>el('li',{text:o.number+' · '+o.customer}))));
 if(data.sales_without_amount.length)historical.append(el('p',{text:'Sin importe aprobado comprobable (excluidos de los importes): '+data.sales_without_amount.join(', ')}));
}
function showHistoryExport(saved){const dialog=$('#history-export-dialog');$('#history-export-order').textContent=saved.number+' · '+saved.customer;const formats=$('#history-export-formats');formats.replaceChildren(...[['pdf','PDF','Para imprimir o compartir'],['jpg','JPG','Imagen'],['png','PNG','Imagen de alta calidad'],['xlsx','Excel','Planilla editable']].map(([kind,label,description])=>el('a',{class:'button secondary history-format',href:API+'/orders/'+encodeURIComponent(saved.id)+'/export/'+kind,'aria-label':'Descargar '+label,onclick:()=>dialog.close()},[el('strong',{text:label}),el('small',{text:description})])));dialog.showModal();}
function lotForm(kind,target){const data={kind,material_id:state.config.materials.find(m=>m.active!==false&&!m.deleted&&m.colors.some(c=>!c.deleted))?.id,width_cm:280,length_m:kind==='rollo'?50:1,location:'',origin:'',minimum_m:state.config.stock_min_m};data.color_id=colorOptions(data.material_id)[0]?.[0]||'';const form=el('form',{class:'card'}),grid=el('div',{class:'grid'});let colors;grid.append(field('Tela',data.material_id,v=>{data.material_id=v;data.color_id=colorOptions(v)[0]?.[0]||'';const select=colors.querySelector('select');select.replaceChildren(...colorOptions(v).map(([value,text])=>el('option',{value,text})));},state.config.materials.filter(m=>m.active!==false&&!m.deleted&&m.colors.some(c=>!c.deleted)).map(m=>[m.id,m.name])));colors=field('Color',data.color_id,v=>data.color_id=v,colorOptions(data.material_id));grid.append(colors);for(const [k,label,type]of [['width_cm','Ancho real cm','number'],['length_m','Largo real m','number'],['location','Ubicación','text'],['origin','Origen / pedido de corte','text'],['minimum_m','Mínimo m','number']])grid.append(field(label,data[k],v=>data[k]=v,null,type,{step:'any',min:0}));form.append(el('h3',{text:kind==='rollo'?'Entrada de rollo':'Agregar retazo'}),grid,el('button',{type:'submit',text:'Registrar entrada'}));form.addEventListener('submit',task(async()=>{await api('/lots','POST',data);await refresh();notice('Entrada registrada con trazabilidad.');}));$(target).replaceChildren(form);}
function lotRow(l){const mat=material(l.material_id),color=mat?.colors.find(c=>c.id===l.color_id);const row=el('div',{class:'list-row'},[el('div',{},[el('strong',{text:(mat?.name||l.material_id)+' · '+(color?.name||l.color_id)}),el('p',{text:l.width_cm+' cm × '+l.length_m+' m · libres '+l.available_m+' m · '+l.status}),el('p',{class:'muted',text:l.id+' · '+l.location+' · origen: '+l.origin})])]);if(l.kind==='rollo'&&l.available_m<=l.minimum_m)row.append(el('span',{class:'warning',text:'Poco stock'}));row.append(el('button',{text:'Ajustar',class:'secondary',onclick:()=>{const form=el('form',{class:'card'}),data={revision:l.revision||1,width_cm:l.width_cm,length_m:l.length_m,location:l.location,minimum_m:l.minimum_m,reason:''};for(const [k,label,type]of [['width_cm','Ancho cm','number'],['length_m','Largo actual m','number'],['minimum_m','Mínimo m','number'],['location','Ubicación','text'],['reason','Motivo obligatorio','text']])form.append(field(label,data[k],v=>data[k]=v,null,type,{step:'any',min:0}));form.append(el('button',{type:'submit',text:'Confirmar ajuste'}));form.addEventListener('submit',task(async()=>{await api('/lots/'+l.id,'POST',data);await refresh();notice('Ajuste registrado.');}));row.append(form);}}));return row;}
function renderRemnants(){const f=$('#filter-material').value,c=$('#filter-color').value.toLowerCase(),w=Number($('#filter-width').value),h=Number($('#filter-length').value);const lots=state.lots.filter(l=>l.kind==='retazo'&&(!f||l.material_id===f)&&l.width_cm>=w&&l.available_m>=h&&(!c||((material(l.material_id)?.colors.find(x=>x.id===l.color_id)?.name||'')+' '+l.color_id).toLowerCase().includes(c)));$('#remnants-list').replaceChildren(...lots.sort((a,b)=>a.width_cm*a.length_m-b.width_cm*b.length_m).map(lotRow));if(!lots.length)$('#remnants-list').append(el('p',{text:'No hay retazos que coincidan con los filtros.'}));}
function renderLots(){lotForm('rollo','#roll-form');lotForm('retazo','#remnant-form');$('#rolls').replaceChildren(...state.lots.filter(l=>l.kind==='rollo').map(lotRow));if(!state.lots.some(l=>l.kind==='rollo'))$('#rolls').append(el('p',{text:'Sin rollos registrados. Cargá las existencias reales; no se crea stock inicial ficticio.'}));const select=$('#filter-material'),old=select.value;select.replaceChildren(el('option',{value:'',text:'Todas las telas'}),...state.config.materials.map(m=>el('option',{value:m.id,text:m.name})));select.value=old;renderRemnants();$('#movements').replaceChildren(...[...state.movements].reverse().map(m=>el('p',{text:m.at+' · '+m.event+' · '+m.lot_id+' · '+(m.length_m!==undefined?m.length_m+' m':m.quantity+' '+m.unit)+' · '+m.actor+(m.reason?' · '+m.reason:'')})));}
function renderColumnOptions(){const root=$('#column-options');root.replaceChildren(...Object.entries(state.columns).map(([k,label])=>check(label,state.preferences.includes(k),task(async c=>{const input=c.target||c;const next=input.checked?[...state.preferences,k]:state.preferences.filter(x=>x!==k);if(!next.length){input.checked=true;throw Error('Seleccioná al menos una columna');}await api('/preferences','POST',{columns:next});state.preferences=next;renderClient();}))));}
function renderClient(){if(currentTab!=='client')return;const root=$('#client-preview'),exports=$('#client-exports');exports.replaceChildren();root.replaceChildren();if(!order){root.append(el('p',{text:'Guardá o abrí un presupuesto para previsualizarlo.'}));return;}
 const url=API+'/orders/'+order.id;
 root.append(el('iframe',{class:'official-preview',title:'Presupuesto oficial BARÓN',src:url+'/preview?revision='+order.revision}));
 for(const kind of ['pdf','jpg','png','xlsx'])exports.append(el('a',{class:'button',href:url+'/export/'+kind,text:kind.toUpperCase()}));
 exports.append(el('p',{class:'muted',text:'Las imágenes multipágina se entregan en ZIP con todas las páginas.'}));}

function aggregate(units){const map=new Map();for(const u of units){const key=JSON.stringify(['room','detail','width_cm','height_cm','material','color','unit_price','zocalo','chain','mount','guides'].map(k=>u[k]));if(!map.has(key))map.set(key,{...u,quantity:0,subtotal:0});const r=map.get(key);r.quantity++;r.subtotal=Math.round((r.subtotal+u.unit_price)*100)/100;}return [...map.values()];}

function clientRows(o){return aggregate(o.units).map(row=>o.mentirita&&!row.manual?{...row,width_cm:row.width_cm+10,height_cm:row.height_cm+10}:row);}
function updateStatusControls(){if(!order)return;const same=$('#status-select').value===order.status;$('#change-status').disabled=same;$('#status-explanation').textContent=same?'Estado actual: '+order.status+'. Cambiar el estado no descuenta stock físico.':'Confirmá para aplicar el cambio de estado.';}
function renderApprovedOrders(){if(!state)return;const select=$('#bom-order-select'),search=$('#bom-order-search').value.toLowerCase();const all=state.orders.filter(o=>o.status!=='presupuesto'),visible=all.filter(o=>(o.number+' '+o.customer).toLowerCase().includes(search)).sort((a,b)=>b.number.localeCompare(a.number));select.replaceChildren(el('option',{value:'',text:visible.length?'Elegí un presupuesto aprobado':'Sin presupuestos aprobados para mostrar'}),...visible.map(o=>el('option',{value:o.id,text:o.number+' · '+o.customer+' · '+fmt(o.total)})));select.value=order&&order.status!=='presupuesto'?order.id:'';select.disabled=!visible.length;$('#approved-summary').textContent=all.length+' presupuesto(s) aprobado(s). Consultarlos no agrega reservas ni modifica el stock.';}
async function selectBomOrder(){const id=$('#bom-order-select').value;if(!id)return;if(dirty&&!confirm('¿Descartar los cambios sin guardar del cotizador y abrir este despiece?')){renderApprovedOrders();return;}applyOrder(await api('/orders/'+id));notice('Despiece cargado. Consultarlo no modifica las reservas.');}
function showPriceChoice(){if(order.government)return;const dialog=$('#price-choice-dialog'),pct=order.happy_rate_snapshot??state.config.happy_markup_pct??10;const base=order.units.reduce((sum,u)=>sum+(u.normal_unit_price??u.unit_price),0)*(1-order.discount_pct/100);const happy=order.units.reduce((sum,u)=>sum+Math.round((u.normal_unit_price??u.unit_price)*(1+pct/100)*100)/100,0)*(1-order.discount_pct/100);$('#happy-choice-label').textContent='Con ajuste +'+pct+'%';$('#happy-choice-total').textContent=fmt(happy);$('#normal-choice-total').textContent=fmt(base);$('#price-choice-error').textContent='';dialog.showModal();}
async function choosePrice(choice){const happy=$('#choose-happy'),normal=$('#choose-normal');happy.disabled=normal.disabled=true;try{applyOrder(await api('/orders/'+order.id+'/price-choice','POST',{choice,revision:order.revision}));rememberSavedOrder();$('#price-choice-dialog').close();notice(choice==='happy'?'Ajuste comercial aplicado y guardado. No se acumula si lo elegís otra vez.':'Precio normal guardado.');}catch(error){$('#price-choice-error').textContent=error.message;}finally{happy.disabled=normal.disabled=false;}}

$('#status-select').addEventListener('change',updateStatusControls);
$('#bom-order-search').addEventListener('input',renderApprovedOrders);
$('#bom-order-select').addEventListener('change',task(selectBomOrder));
$('#refresh-approved').addEventListener('click',task(async()=>{await refresh();notice('Listado de aprobados actualizado.');}));
$('#mentirita').addEventListener('change',mark);
$('#choose-happy').addEventListener('click',()=>choosePrice('happy'));
$('#choose-normal').addEventListener('click',()=>choosePrice('normal'));
$('#close-history-export').addEventListener('click',()=>$('#history-export-dialog').close());
document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>showTab(b.dataset.tab)));
$('#add-group').addEventListener('click',()=>{groups.push(newGroup());mark();renderGroups();$('#groups').lastElementChild?.scrollIntoView({behavior:'smooth',block:'start'});});
$('#new-order').addEventListener('click',resetOrder);
$('#order-form').addEventListener('input',()=>{dirty=true;});
$('#calculate').addEventListener('click',task(async()=>{const r=await api('/preview','POST',payload());renderTotals(r);notice('Cálculo actualizado. No se modificó el stock.');}));
let savingOrder=false;
function rememberSavedOrder(){
 const keys=['id','number','customer','city','date','status','total','revision','updated_at','created_at','first_approved_at','fabrication_started_at','delivered_at','status_history'];
 const summary={...Object.fromEntries(keys.map(k=>[k,order[k]])),...confirmationCounts(order)};
 state.orders=state.orders.filter(o=>o.id!==order.id).concat([summary]);
 renderHistory();renderApprovedOrders();
}
$('#order-form').addEventListener('submit',task(async()=>{
 if(savingOrder)return;
 savingOrder=true;const button=$('#order-form button[type="submit"]');
 button.disabled=true;button.textContent='Guardando…';button.setAttribute('aria-busy','true');
 notice('Guardando presupuesto…');
 try{const r=await api('/orders','POST',payload());applyOrder(r);rememberSavedOrder();notice('Presupuesto guardado. No se descontó stock.');showPriceChoice();}
 finally{savingOrder=false;button.disabled=false;button.textContent='Guardar presupuesto';button.removeAttribute('aria-busy');}
}));
$('#change-status').addEventListener('click',task(async()=>{requireSaved();await changeOrderStatus(order,$('#status-select').value);}));
$('#duplicate-order').addEventListener('click',task(async()=>{requireSaved();applyOrder(await api('/orders/'+order.id+'/duplicate','POST',{}));await refresh();notice('Pedido duplicado con precios guardados y sin reservas.');}));
$('#save-bom').addEventListener('click',task(async()=>{requireSaved();applyOrder(await api('/orders/'+order.id+'/bom','POST',{lines:order.bom,revision:order.revision}));notice('Despiece guardado con auditoría. El precio comercial se conserva.');}));
$('#find-remnants').addEventListener('change',task(async()=>{const root=$('#remnant-results');root.hidden=!$('#find-remnants').checked;root.replaceChildren();if(root.hidden)return;requireSaved();const results=await api('/orders/'+order.id+'/remnants');for(const line of order.bom.filter(l=>l.fabric)){const options=results[line.id]||[];root.append(el('h4',{text:'Cortina '+line.curtain+' · '+line.cut_width_cm+' × '+line.cut_height_cm+' cm'}));if(!options.length)root.append(el('p',{text:'Sin retazos compatibles disponibles.'}));else root.append(field('Retazo para esta unidad',line.remnant_id||'',v=>line.remnant_id=v,[['','Usar rollo'],...options.map(l=>[l.id,l.id+' · '+l.width_cm+' cm × '+l.length_m+' m · '+l.location])]));}root.append(el('p',{text:'Guardá el despiece para conservar la selección. La aprobación confirma la reserva.'}));}));
$('#history-search').addEventListener('input',renderHistory);
$('#history-trash').addEventListener('change',renderHistory);
for(const id of ['history-status','history-customer','history-number','history-from','history-to'])$('#'+id).addEventListener('input',renderHistory);
if($('#balance-month')){
 const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Argentina/Buenos_Aires',year:'numeric',month:'numeric'}).formatToParts(new Date());
 $('#balance-year').value=parts.find(p=>p.type==='year').value;
 for(let m=1;m<=12;m++)$('#balance-month').append(el('option',{value:m,text:new Date(2000,m-1,1).toLocaleDateString('es-AR',{month:'long'})}));
 $('#balance-month').value=Number(parts.find(p=>p.type==='month').value);
 for(const id of ['balance-month','balance-year'])$('#'+id).addEventListener('change',task(renderBalance));
 $('#balance-refresh').addEventListener('click',task(renderBalance));
}
for(const id of ['filter-material','filter-color','filter-width','filter-length'])$('#'+id).addEventListener('input',renderRemnants);
$('#settings-form')?.addEventListener('submit',task(saveSettings));
window.addEventListener('beforeunload',e=>{if(dirty||configDirty){e.preventDefault();e.returnValue='';}});
initInventoryUI();
task(async()=>{await refresh();resetOrder();})()

function updateGovernment(){$('#order-form').elements.discount_pct.disabled=false;}
$('#government').addEventListener('change',()=>{updateGovernment();mark();});
