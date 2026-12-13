'use strict';
const $=s=>document.querySelector(s);
const data=JSON.parse($('#dataset').textContent);
const methods=['ga','fcfs','edf'];
const names={ga:'Genetik algoritma',fcfs:'FCFS',edf:'EDF'};
const icons={
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 timeline:'M3 3v18h18 M7 6h7v2H7z M12 11h8v2h-8z M7 16h10v2H7z',
 flask:'M9 3h6 M10 3v7l-6 9q-1 2 1 2h14q2 0 1-2l-6-9V3 M8 14h8',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.5 2.6q-1.5.8-1.5 2.4 M12 17h.01',
 sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5L19 19 M5 19l1.5-1.5 M17.5 6.5L19 5',
 moon:'M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z',
 cal:'M3 7q0-2 2-2h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2z M7 3v4 M17 3v4 M3 10h18',
 down:'M6 9l6 6 6-6',play:'M6 4l13 8-13 8Z',
 folder:'M3 18V5q0-1 1-1h6l2 3h8q1 0 1 1v11q0 1-1 1H4q-1 0-1-2Z M3 10h18',
 car:'M3 11l2.5-5q.5-1 2-1h9q1.5 0 2 1l2.5 5v8h-3v-2H6v2H3z M3 11h18 M6 14h2 M16 14h2',
 bolt:'M14 2L4 14h7l-1 8 10-12h-7z',peak:'M2 13h5l3-9 4 16 3-10 2 3h3',
 coin:'M18 6c0 2-3.3 3.5-7.5 3.5S3 8 3 6s3.3-3.5 7.5-3.5S18 4 18 6z M3 6v5c0 2 3 3.5 7 3.5 M3 11v5q0 3 7 3 M18 6v3 M22 16a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
 pin:'M20 10q0 5-8 12Q4 15 4 10a8 8 0 1 1 16 0z M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 check:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0 M8 12l3 3 5-6',
 right:'M4 12h15 M13 6l6 6-6 6',x:'M6 6l12 12 M6 18L18 6',
 save:'M12 3v12 M7 10l5 5 5-5 M4 16v4h16v-4',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M12 11v6 M12 7v.4'
};
function icon(k){return `<svg viewBox="0 0 24 24" class="i" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[k]}"/></svg>`}
function num(x,k=2,min=0){return x==null?'–':Number(x).toLocaleString('tr-TR',{maximumFractionDigits:k,minimumFractionDigits:min})}
const sw=m=>`<i class="swatch" style="--color:var(--${m})"></i>`;
const pad=n=>String(n).padStart(2,'0');
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const gsel=$('#group'),dlg=$('#modal'), view=$('#view');
let offset=Number(Object.keys(data.groups)[0]||0), fresh=null, active='ga', mode='power', tab='genel',visible=new Set(methods),busy=false;
const group=()=>fresh||data.groups[offset];
function local(t){
 const g=group();
 return new Date(Date.parse(g.origin.slice(0,19)+'Z')+Math.round(t*g.slotHours*3600)*1000);
}
function clock(t,seconds=false){
 if(t==null)return 'Atanamadı';
 const d=local(t);
 return pad(d.getUTCHours())+':'+pad(d.getUTCMinutes())+(seconds?':'+pad(d.getUTCSeconds()):'');
}
function date(t){return local(t).toLocaleDateString('tr-TR',{timeZone:'UTC',day:'numeric',month:'short'})}
function when(t){return t==null?'Atanamadı':date(t)+' '+clock(t,true)}
function chartMini(values,col){
 let mx=Math.max(...values,1);
 return `<svg class="spark" viewBox="0 0 85 30" preserveAspectRatio="none" aria-hidden="true">${Array.from({length:17},(_,i)=>{
   const part=values.slice(Math.floor(i*values.length/17),Math.ceil((i+1)*values.length/17));
   const h=Math.max(2,Math.max(...part)/mx*27);
   return `<rect x="${i*5}" y="${29-h}" width="3" height="${h}" rx="1.4" fill="var(--${col})" opacity="${.16+.53*h/27}"/>`;
 }).join('')}</svg>`;
}
function kpis(){
 const g=group(),p=g.plans[tab==='plan'?active:'ga'],n=g.sessions.length;
 const card=(label,ic,c,v,u,hint,state='',art='')=>`<article class="kpi" style="--accent:var(--${c})">
 <div class="k-label"><span>${icon(ic)}</span>${label}</div>${art}
 <div class="score">${v}<small>${u}</small></div><div class="hint ${state}">${state==='ok'?icon('check'):''}${hint}</div></article>`;
 const hit=p.valid&&Math.abs(p.cost-g.bound)<1e-8;
 return `<div class="kpis">${card('Tamamlanan oturum','car','green',p.completed,'/ '+n,p.valid?'Tüm hedefler karşılandı':'Plan geçersiz',p.valid?'ok':'warn')}
 ${card('Aktarılan enerji','bolt','fcfs',num(p.delivered,3),'kWh','%'+num(100*p.delivered/p.target)+' hedef karşılama')}
 ${card('Pik güç','peak','edf',num(p.peak),'kW',p.excess?'Güç sınırı aşıldı':'Şebeke sınırı '+num(g.limit)+' kW',p.excess?'warn':'',chartMini(p.power,'edf'))}
 ${card('Şarj maliyeti','coin','gold',num(p.cost,5,5),'birim',!p.valid?'Tam hizmet sağlanmadı':hit?'Alt sınıra ulaşıldı':'Alt sınır '+num(g.bound,5,5),!p.valid?'warn':hit?'ok':'')}</div>`;
}
function comparison(){
 const g=group(), all=methods.every(m=>g.plans[m].valid);
 const bars=methods.map(m=>{
   const p=g.plans[m],pc=100*p.delivered/p.target;
   return `<div class="method" style="--color:var(--${m})"><div class="compare-label"><span class="marker">${sw(m)}${names[m]}</span><span class="percent">%${num(pc)}</span></div>
   <div class="track"><div style="width:${pc}%"></div></div>
   <div class="row detail"><span>${p.completed}/${g.sessions.length} oturum</span><span>${num(p.delivered,3)} kWh</span></div></div>`
 }).join('');
 return `<article class="panel compare"><h2>Yöntem karşılaştırması</h2><div class="sub">Karşılanan enerji oranı</div>${bars}
 <div class="bottom"><div class="info">${icon("info")}<span>${all?'Üç yöntem de enerji hedefini karşıladı. Maliyetler tam hizmet için karşılaştırılabilir.':'Eksik enerji veren planların maliyeti tam hizmetle karşılaştırılmaz.'}</span></div></div></article>`;
}
function menu(opts,key,value){
 return `<div class="menu">${Object.entries(opts).map(([k,t])=>`<button data-${key}="${k}" class="${k===value?'selected':''}" aria-pressed="${k===value}">${t}</button>`).join('')}</div>`;
}
function profile(){
 return `<article class="panel"><div class="sect-head"><h2>${mode==='power'?'Güç profili':'Elektrik tarifesi'}</h2>${menu({power:'Güç',tariff:'Tarife'},'mode',mode)}</div>
 <div class="legend">${mode==='power'?methods.map(m=>`<button data-line="${m}" aria-pressed="${visible.has(m)}" class="${visible.has(m)?'':'off'}">${sw(m)}${names[m]}</button>`).join('')+
 `<span class="key"><i class="limit"></i>Sınır ${num(group().limit)} kW</span>`:`<span class="key">${sw('gold')}Yerel saatlere göre birim/kWh</span>`}</div>
 <div class="graph" data-chart="${mode}" tabindex="0" role="group" aria-label="Zaman grafiği. Dilimleri ok tuşlarıyla inceleyin."></div></article>`
}
function timeline(short){
 const g=group(),n=g.tariffs.length, t=g.plans[active].starts, w=100/n;
 let ticks='';for(let i=0;i<n-2;i+=g.tariffs.length>60?12:8)ticks+=`<span style="left:${w*i}%">${clock(i)}</span>`;
 const rows=g.sessions.map((s,i)=>{
  const start=t[i],end=start==null?null:start+s.duration;
  const label=`Oturum ${pad(s.id)}`;
  return `<tr data-session="${i}"><td><button class="car" data-detail="${i}">${icon('car')}${label}</button></td><td>${num(s.kwh,3)}</td>
  <td><button class="barline" data-detail="${i}" aria-label="${label} detayları" title="${label} • ${when(start)}${end===null?'':' – '+when(end)}">
  <span class="window" style="left:${s.arrival*w}%;width:${(s.departure-s.arrival)*w}%"></span>
  ${start==null?'':`<span class="charge" style="left:${start*w}%;width:${s.duration*w}%"></span>`}</button></td>
  <td class="${start===null?'warn':''}">${clock(start)}</td></tr>`
 });
 return `<section class="panel"><div class="sect-head"><h2>${short?'Şarj çizelgesi':'Oturum çizelgesi'}</h2>
 <div class="inline">${menu({ga:'GA',fcfs:'FCFS',edf:'EDF'},'method',active)}
 ${short?`<a class="link" href="#plan">Tümünü gör ${icon('right')}</a>`:`<button data-download="plan" class="link">${icon("save")}CSV indir</button>`}</div></div>
 <div class="legend"><span class="marker">${sw('faint')}Park süresi</span><span class="marker">${sw(active)}Şarj süresi</span><span class="suffix">${names[active]}${active==='ga'?' · Tohum '+g.seed:''}</span></div>
 <div class="tablewrap"><table class="timeline" style="--color:var(--${active});--ticks:repeating-linear-gradient(90deg,var(--edge) 0 1px,transparent 1px ${w*(n>60?12:8)}%)">
 <thead><tr><th>Oturum</th><th>kWh</th><th><div class="axis">${ticks}</div></th><th>Başlangıç</th></tr></thead>
 <tbody>${(short?rows.slice(0,6):rows).join('')}</tbody></table></div>
 <p class="note">Ayrıntılar için bir oturuma tıkla. Saatler tesisin yerel saatidir.</p></section>`;
}

function experiments(){
 const g=group(), runs=g.runs, good=runs.filter(r=>r.valid),hits=good.filter(r=>Math.abs(r.cost-g.bound)<.00001);
 const stats=`<section class="panel"><div class="sect-head"><h2>${fresh?'Son simülasyon':'Tohum sonuçları'}</h2><button class="link" data-download="runs">${icon('save')} CSV indir</button></div>
 <p class="sub">${good.length}/${runs.length} geçerli plan · ${hits.length} kez alt sınıra erişildi · ${g.config.population} birey · ${g.config.generations} nesil</p>
 <div class="tablewrap"><table><thead><tr><th>Tohum</th><th>En iyi nesil</th><th>Maliyet</th><th>Pik güç</th><th>Süre</th><th>Plan durumu</th></tr></thead>
 <tbody>${runs.map(r=>`<tr><td>${r.seed}${r.seed===g.seed?' <span class="ok"> · Seçili plan</span>':''}</td>
 <td>${r.generation}</td><td>${num(r.cost,5,5)}</td><td>${num(r.peak)} kW</td><td>${num(r.seconds,3)} sn</td>
 <td class="${r.valid?'ok':'warn'}">${!r.valid?'Geçersiz':Math.abs(r.cost-g.bound)<.00001?'Alt sınırda':'Geçerli'}</td></tr>`).join('')}</tbody></table></div></section>`;
 const configs={base:'Referans',pop40:'40 birey',pop120:'120 birey',mut0:'Mutasyon kapalı',mut10:'%10 mutasyon',mut40:'%40 mutasyon',cross0:'Çaprazlama kapalı',cross65:'%65 çaprazlama',cross100:'%100 çaprazlama',small:'Küçük grup',large:'Büyük grup'};
 const extra=data.experiments.length?`<section class="panel"><div class="sect-head"><h2>Parametre deneyleri</h2><span class="suffix">${data.experiments.reduce((acc,e)=>acc+e.runs,0)} kayıtlı koşu</span></div>
 <p class="sub">Ayrı deney arşivi · İlk 21, 25 ve 30 kayıttan seçilen gruplar. Üstteki kayıt filtresinden bağımsızdır.</p>
 <div class="tablewrap"><table><thead><tr><th>Koşul</th><th>Oturum</th><th>Ort. maliyet</th><th>En düşük</th><th>Alt sınıra erişim</th><th>Ort. CPU</th></tr></thead>
 <tbody>${data.experiments.map(e=>`<tr><td>${esc(configs[e.case]||e.case)}</td><td>${e.sessions}</td><td>${num(e.mean_cost,5,5)}</td><td>${num(e.min_cost,5,5)}</td><td>${e.bound_hits}/${e.runs}</td><td>${num(e.mean_cpu_s)} sn</td></tr>`).join('')}</tbody></table></div></section>`:'';
 const curve= g.history.length?`<section class="panel"><div class="sect-head"><h2>GA yakınsaması</h2><span class="marker">${sw('ga')}En iyi planın maliyeti · Tohum ${g.seed}</span></div>
 <p class="sub">Yatay eksen nesil numarasını, dikey eksen maliyet birimini gösterir.</p><div class="graph" data-chart="cost" aria-label="Nesillere göre maliyet" tabindex="0"></div></section>`:'';
 return curve+stats+extra;
}
function drawGraph(el){
 const g=group(), type=el.dataset.chart, cost=type==='cost', power=type==='power', compact=el.clientWidth<535;
 const width=el.clientWidth,height=el.clientHeight, left=cost?53:power?31:43, right=width-17, top=17, base=height-29;
 const series=power?['fcfs','edf','ga'].filter(m=>visible.has(m)).map(m=>({m,values:g.plans[m].power,name:names[m]})):
 cost?[{m:'ga',values:g.history.map(p=>p.cost),name:'Maliyet'}]:[{m:'gold',values:g.tariffs,name:'Birim/kWh'}];
 const n=series[0].values.length;
 const nums=series.flatMap(s=>s.values);
 const max=power?Math.max(...nums,g.limit)+g.charger:cost?Math.max(...nums)+.04:Math.max(...nums)*1.15;
 const min=cost?Math.max(0,Math.min(...nums)-.04):0;
 const X=i=>left+(right-left)*i/(cost?n-1:n),Y=v=>base-(v-min)*(base-top)/(max-min);
 let markup='';
 for(let i=0;i<=(power?Math.round(max/g.charger):5);i++){
   const v=power?i*g.charger:min+i*(max-min)/5,y=Y(v);
   markup+=`<line x1="${left}" x2="${right}" y1="${y}" y2="${y}" stroke="var(--edge)" stroke-dasharray="3 4"/>
   <text x="${left-9}" y="${y+4}" text-anchor="end">${num(v,2)}</text>`;
 }
 const step=cost?Math.max(1,Math.ceil((n-1)/(compact?5:10))):n>60?(compact?16:8):(compact?12:6);
 for(let i=0;i<n;i+=step)markup+=`<text x="${X(i)}" y="${base+22}" text-anchor="middle">${cost?i:clock(i)}</text>`;
 const area=s=>{
   let path=`M ${left} ${Y(s.values[0])}`;
   s.values.forEach((v,i)=>{if(i)path+=`H${X(i)}V${Y(v)}`});
   return path+`H${right}`;
 };
 const main=series[series.length-1],fill=`var(--${main.m})`;
 markup+=`<defs><linearGradient id="shade" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${fill}" stop-opacity=".32"/><stop offset="1" stop-color="${fill}" stop-opacity=".025"/></linearGradient></defs>
 <path d="${area(main)}V${base}H${left}Z" fill="url(#shade)"/>`;
 for(const s of series) markup+=`<path d="${area(s)}" fill="none" color="var(--${s.m})" stroke="currentColor" stroke-width="${s===main?2.65:1.8}" stroke-linejoin="round" opacity="${s===main?1:.82}"/>`;
 if(power)markup+=`<path d="M${left} ${Y(g.limit)}H${right}" stroke="var(--bad)" fill="none" stroke-width="1.45" stroke-dasharray="6 5"/>`;
 el.innerHTML=`<svg aria-hidden="true">${markup}</svg><div hidden class="cursor"></div><div hidden class="tooltip"></div>`;
 const tip=el.querySelector('.tooltip'),cursor=el.querySelector('.cursor');
 let at=0;
 function show(i){
   at=Math.min(n-1,Math.max(0,i));
   const x=X(at+(cost?0:.5));
   tip.hidden=cursor.hidden=false;cursor.style.left=x+'px';
   tip.innerHTML=`<b>${cost?'Nesil '+at:date(at)+' · '+clock(at)}</b>`+
     [...series].reverse().map(s=>`<div class="row"><span class="key">${sw(s.m)}${s.name}</span><b>${num(s.values[at],5)}${power?' kW':''}</b></div>`).join('')+
     (cost&&!g.history[at].valid?'<span class="warn">Geçersiz aday</span>':'');
   tip.style.left=Math.max(0,Math.min(width-tip.offsetWidth,x+(x<width/2?10:-tip.offsetWidth-10)))+'px';
 }
 el.onpointermove=e=>show(Math.floor((e.clientX-el.getBoundingClientRect().left-left)/(right-left)*(cost?n-1:n)+(cost ? 0.5 : 0)));
 el.onpointerleave=el.onblur=()=>tip.hidden=cursor.hidden=true;
 el.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(at+(e.key==='ArrowRight'?1:-1))}};
}
const observer=new ResizeObserver(entries=>{for(const e of entries)if(e.target.isConnected&&e.contentRect.width>0)drawGraph(e.target)});
function compareSaved(g){
 const saved=data.groups[offset], run=g.runs[0];
 if(!Object.keys(saved.config).every(key=>g.config[key]===saved.config[key]))return 'Parametreler kayıtlı deneyden farklı.';
 const original=saved.runs.find(r=>r.seed===g.seed);
 if(!original)return 'Bu tohum için kayıtlı ölçüm yok.';
 const same=original.generation===run.generation && original.valid===run.valid &&
   original.peak===run.peak && Math.abs(original.cost-run.cost)<.00001;
 if(!same)return 'Sonuçlar bu tohumun kayıtlı ölçümlerinden farklı.';
 if(g.seed!==saved.seed)return `Tohum ${g.seed} için maliyet, pik güç ve en iyi nesil kayıtla eşleşti.`;
 const starts=g.plans.ga.starts, previous=saved.plans.ga.starts;
 return starts.length===previous.length && starts.every((s,i)=>s===previous[i])
   ? `Kayıtlı planla ${starts.length} oturumun başlangıcı ve toplam maliyet eşleşti.`
   : 'Maliyet eşleşti. Şarj başlangıçları farklı.';
}
function render(){
 observer.disconnect();
 const g=group();
 tab=['plan','deneyler'].includes(location.hash.slice(1))?location.hash.slice(1):'genel';
 document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+tab));
 $('#title').textContent={genel:'Şarj optimizasyonu',plan:'Şarj planı',deneyler:'Deney sonuçları'}[tab];
 if(!g){
   $('#launch').hidden=true;gsel.parentNode.hidden=true;
   view.innerHTML=`<div class="panel"><h2>Kayıtlı veriler okunamadı</h2><p class="note">data/raw/acn_sessions.json dosyasını ve sonuç klasörlerini kontrol edin. Eksik planları aşağıdaki komutlarla oluşturup sayfayı yenileyin.</p>${data.errors.map(x=>`<p><code>${esc(x)}</code></p>`).join('')}</div>`;
   return;
 }
 const end=g.tariffs.length;
 $('#meta').innerHTML=`${icon('pin')}<b>Caltech</b><em></em>${date(0)} – ${date(end)} ${local(end).getUTCFullYear()}<em class="extra"></em><span class="extra">${num(g.slotHours*60)} dk dilimler</span><em></em>${tab==='plan'&&active!=='ga'?names[active]:'GA · Tohum '+g.seed}`;
 $('#messages').innerHTML=(fresh?`<div class="msg"><span>Tek koşu · ${g.config.population} birey, ${g.config.generations} nesil · ${num(g.runs[0].seconds)} sn · ${g.plans.ga.valid?'Geçerli plan':'Geçersiz aday'}<span class="repeat-summary">${compareSaved(g)}</span></span><button class="link" data-reset>Kaydedilen plana dön</button></div>`:'')+
 data.errors.map(x=>`<p class="msg">Eksik veya uyumsuz kayıt grubu için çalıştırın <code>${esc(x)}</code></p>`).join('');
 view.innerHTML=tab==='genel'?kpis()+`<div class="duo">${profile()}${comparison()}</div>`+timeline(true):tab==='plan'?kpis()+timeline(false):experiments();
 document.querySelectorAll('.graph').forEach(el=>observer.observe(el));
}

function modal(title,body){
 $('#modal-content').innerHTML=`<div class="row"><h2 id="modal-title">${title}</h2><button class="icon" data-close aria-label="Kapat">${icon('x')}</button></div>${body}`;
 dlg.showModal();
}
function facts(list){
 return `<div class="facts">${list.map(([a,b])=>`<div class="row"><span>${a}</span><b>${b}</b></div>`).join('')}</div>`;
}
function detail(i){
 const g=group(),s=g.sessions[i];
 modal('Oturum '+pad(s.id),`<p>${num(s.kwh,3)} kWh hedef · ${num(s.duration*g.slotHours*60,1)} dakika şarj süresi</p>`+
 facts([['Bağlantı',when(s.arrival)],['Ayrılış',when(s.departure)],['En erken başlangıç',when(s.first)],['En geç başlangıç',when(s.last)]])+
 `<p>Yöntemlere göre şarj başlangıcı</p>`+facts(methods.map(m=>[names[m],when(g.plans[m].starts[i])]))+
 `<p class="note">Saatler Caltech yerel saatidir. Oturum numarası bu grup içindeki sırayı gösterir.</p>`)
}
function toast(msg){
 $('#toast').textContent=msg;$('#toast').hidden=false;
 clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('#toast').hidden=true,4200);
}
function download(kind){
 const g=group();
 const rows=kind==='runs'?[['Tohum','En iyi nesil','Maliyet','Pik kW','Süre sn','Geçerli'],...g.runs.map(r=>[r.seed,r.generation,r.cost,r.peak,r.seconds,r.valid])]:
 [['Oturum','Hedef kWh','Bağlantı','Ayrılış','GA (tohum '+g.seed+')','FCFS','EDF'],...g.sessions.map((s,i)=>[s.id,s.kwh,when(s.arrival),when(s.departure),...methods.map(m=>when(g.plans[m].starts[i]))])];
 const csv=rows.map(r=>r.map(x=>typeof x==='number'?String(x).replace('.',','):x).join(';')).join('\r\n');
 const a=document.createElement('a');a.download=`VoltPlan-${kind}-${offset+1}-${offset+25}.csv`;
 a.href=URL.createObjectURL(new Blob(['\uFEFF',csv],{type:'text/csv;charset=utf-8'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
}
function launch(){
 if(!data.live){
   modal('Yeni simülasyon',`<p>Bu HTML kopyası kayıtlı sonuçları çevrimdışı gösterir. Yeni GA koşusu için proje klasöründe şu komutu çalıştır.</p><p><code>python web_ui.py</code></p><p>Yerel panel otomatik açılır. Şimdi açıksa buradan ulaşabilirsin.</p><a class="btn primary" href="http://127.0.0.1:8765/" target="_blank" rel="noopener">Yerel paneli aç ${icon('right')}</a>`);
   return;
 }
 const g=group(),cfg=g.config;
 const field=(name,title,v,min,max)=>`<label>${title}<input type="number" name="${name}" min="${min}" max="${max}" step="1" value="${v}" required></label>`;
 modal('Yeni simülasyon',`<p>${offset+1}–${offset+25}. kayıtlar · ${g.sessions.length} uygun oturum · ${g.limit} kW sınır</p><form id="runform">
 <div class="fields">${field('seed','Rastgelelik tohumu',42,0,999999)}${field('population','Popülasyon (8–120)',cfg.population,8,120)}
 ${field('generations','Nesil (1–200)',cfg.generations,1,200)}${field('mutation','Mutasyon (%)',Math.round(cfg.mutation*100),0,100)}
 ${field('crossover','Çaprazlama (%)',Math.round(cfg.crossover*100),0,100)}</div>
 <button type="button" class="link" id="repeat">Kayıtlı planın ayarlarını yükle · Tohum ${data.groups[offset].seed}</button>
 <p class="info">${icon('info')}Aynı veride aynı ayar ve tohumla planı tekrarlayabilirsin. Süre değişebilir. Bu deneme kayıtlı dosyaları değiştirmez.</p><div class="error" role="alert"></div>
 <div class="row"><button type="button" class="link" id="fast">Hızlı deneme · 20 nesil</button><button class="btn primary" type="submit">${icon('play')}Çalıştır</button></div>
 </form>`);
 $('#repeat').onclick=()=>{
   const saved=data.groups[offset], cfg=saved.config, fields=$('#runform').elements;
   fields.seed.value=saved.seed;
   fields.population.value=cfg.population;
   fields.generations.value=cfg.generations;
   fields.mutation.value=Math.round(cfg.mutation*100);
   fields.crossover.value=Math.round(cfg.crossover*100);
 };
 $('#fast').onclick=()=>{$('[name="population"]').value=40;$('[name="generations"]').value=20};
 $('#runform').onsubmit=async e=>{
   e.preventDefault();if(busy)return;
   const form=e.currentTarget, btn=form.querySelector('[type="submit"]');
   const cfg=Object.fromEntries([...new FormData(form)].map(([k,v])=>[k,Number(v)]));
   cfg.mutation/=100;cfg.crossover/=100;cfg.offset=offset;
   busy=true;form.querySelectorAll('button,input').forEach(b=>b.disabled=true);
   btn.innerHTML='<span class="spinner"></span>Hesaplanıyor';dlg.querySelector('[data-close]').hidden=true;
   try{
     const res=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(cfg)});
     const result=await res.json();if(!res.ok)throw Error(result.error);
     fresh=result;visible=new Set(methods);active='ga';mode='power';dlg.close();render();toast('Simülasyon tamamlandı · Tohum '+result.seed);
   }catch(err){
     form.querySelector('.error').textContent=err.message||'Simülasyon çalıştırılamadı.';
     btn.innerHTML=icon('play')+'Tekrar dene';dlg.querySelector('[data-close]').hidden=false;
     form.querySelectorAll('button,input').forEach(b=>b.disabled=false);
   }finally{busy=false}
 };
}
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)));
$('#cal').innerHTML=icon('cal');$('#caret').innerHTML=icon('down');
$('#source').textContent=data.live?'Yerel sunucu':'Çevrimdışı kopya';
gsel.innerHTML=Object.keys(data.groups).map(x=>`<option value="${x}">${Number(x)+1}–${Number(x)+25}. kayıtlar</option>`).join('');
gsel.onchange=()=>{offset=Number(gsel.value);fresh=null;active='ga';render()};
$('#files').onclick=()=>modal('Sonuç dosyaları',`<p>Komut satırında üretilen sonuçlar proje klasöründe tutulur.</p>${facts([['İlk 25 kayıt','outputs/'],['Sonraki 25 kayıt','outputs/26-50/'],['Parametre deneyleri','outputs/experiments/'],['Ek kontrol','outputs/handbook_comparison/']])}
<p><code>comparison_summary.csv</code> yöntemleri, <code>ga_runs.csv</code> her tohumu, <code>session_plans.csv</code> oturum başlangıçlarını içerir.</p><p>Paneldeki yeni koşular bu dosyaları değiştirmez. Şarj planı ve Deneyler sekmelerinden CSV indirebilirsin.</p>`);
$('#about').onclick=()=>{
 const g=group();
 modal("VoltPlan hakkında",`<p>BM469 · Elektrikli araçlar için şebeke kısıtlı akıllı şarj planlama. ACN-Data kayıtları Caltech tesisine aittir. Geçmişte aktarılan enerji hedef kabul edilir.</p>`+
 (g?facts([['Uygun oturum',g.sessions.length+' / '+g.count],['Süreye sığmayan',g.count-g.sessions.length],['Şarj gücü',g.charger+' kW'],['Sınır',g.limit+' kW'],['GA tohumu',g.seed],['Maliyet alt sınırı',num(g.bound,5,5)]]):'')+
 `<p>Başlangıçlar yarım saat aralıklıdır. Tarife varsayımsaldır. Maliyetler örnek birimle gösterilir.</p><p>FCFS ilk bağlanana, EDF ilk ayrılacak olana öncelik verir. GA geçerli planlar arasında daha düşük maliyeti arar.</p>`);
};
$('#launch').onclick=launch;
function setTheme(light){document.documentElement.classList.toggle('light',light);$('#theme').innerHTML=icon(light?'moon':'sun');$('#theme').title=light?'Cyberpunk teması':'Açık tema'}
setTheme(false);$('#theme').onclick=()=>setTheme(!document.documentElement.classList.contains('light'));
dlg.oncancel=e=>{if(busy)e.preventDefault()};
dlg.onclick=e=>{if(!busy&&(e.target===dlg||e.target.closest('[data-close]')))dlg.close()};
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 const d=b.dataset;
 if(d.line){
   if(visible.has(d.line)){if(visible.size===1)return;visible.delete(d.line)}else visible.add(d.line);
   render();
 }
 if(d.mode){mode=d.mode;render()}
 if(d.method){active=d.method;render()}
 if('detail' in d)detail(Number(d.detail));
 if('download' in d)download(d.download);
 if('reset' in d){fresh=null;render()}
});
window.addEventListener('hashchange',()=>{render();window.scrollTo(0,0)});
render();
