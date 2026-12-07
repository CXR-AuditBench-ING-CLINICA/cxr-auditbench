"use strict";
const groups=[
 ["START",["overview","Overview","◈"],["models","Model Intelligence","◇"],["datasets","Dataset and Lineage","▤"],["benchmark","Benchmark Explorer","⌁"]],
 ["EVIDENCE",["limitations","Limitation Evidence","◉"],["uncertainty","Statistical Uncertainty","↔"],["subgroups","Subgroups and Acquisition","⊞"],["selective","Calibration and Selective Prediction","◔"],["ood","OOD, Shortcuts and Counterfactuals","⊘"],["attribution","Attribution and Localization","◎"],["compute","Computational Reliability","≋"]],
 ["DISSEMINATE",["cards","Model Audit Cards","▣"],["inspect","Evidence Inspector","↗"],["exports","Research Exports","↓"]]
];
const routes=new Map(groups.flatMap(g=>g.slice(1).map(([key,title])=>[key,title])));
const descriptions={
 overview:"Explore model behavior, statistical uncertainty and the limits of each experiment through its source evidence.",
 models:"Compare exact configurations, checkpoint identities and evaluated cohorts.",
 datasets:"Apply eligibility and lineage evidence before interpreting cross-dataset performance.",
 benchmark:"Inspect AUROC, average precision and curve vertices within a selected NIH cohort.",
 limitations:"Separate observed limitations, insufficient statistical support and unavailable validation.",
 uncertainty:"Inspect patient-clustered intervals and the effect of weighting each patient equally.",
 subgroups:"Review prespecified projection, age and sex strata and paired intensity transformations.",
 selective:"Compare balanced error across accepted fractions. Calibration requires admissible fitting and evaluation evidence.",
 ood:"Inspect the validation status for OOD, shortcuts, prompt robustness and counterfactual specificity.",
 attribution:"Compare spatial mass with a uniform baseline and inspect deterministic repeats and classifier randomization.",
 compute:"Distinguish end-to-end runtime, synchronized model forward, recovery and numerical drift.",
 cards:"Open six versioned audit cards with every evaluation family and its available evidence.",
 inspect:"Trace the measurement through its cohort, model configuration, protocol and verified artifact.",
 exports:"Download figures, aggregate results and audited reports from the same evidence register."
};
const $=id=>document.getElementById(id);
let data,manifest,records,route,offset=0;
const state={cohort:"expanded",model:"",checkpoint:"",label:"",protocol:"",dimension:"",reference:"",estimand:""};
const links={};
function el(tag,text,attrs={},children=[]){
 const node=document.createElement(tag);
 if(text!==undefined && text!==null)node.textContent=text;
 for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
 node.append(...children);
 return node;
}
function anchor(text,path,cls){return el("a",text,{href:path,...(cls?{class:cls}:{})});}
function values(...nodes){return el("div",null,{class:"rowlinks"},nodes);}
function heading(title,detail){
 return el("div",null,{},[el("h2",title),...(detail?[el("p",detail,{class:"sub"})]:[])]);
}
function panel(title,detail,...nodes){return el("section",null,{class:"panel"},[el("div",null,{class:"panel-head"},[heading(title,detail)]),...nodes]);}
function n(x,places=4){return x===null||x===undefined?"—":new Intl.NumberFormat("en-US",{maximumFractionDigits:places,minimumFractionDigits:0}).format(x);}
function sci(x){return Math.abs(x)>0&&Math.abs(x)<1e-4?x.toExponential(3):n(x,5);}
function level(r){return r.confidence_level===null?"":n(100*r.confidence_level,1)+"%";} function interval(r){return r.interval?level(r)+" · "+r.interval.map(x=>n(x)).join(" to "):"—";}
function evidenceLink(r,text){return anchor(text||r.metric,"#inspect/"+r.evidence_id);}
function table(header,rows){
 const tr=arr=>el("tr",null,{},arr.map(v=>el("td",v instanceof Node?null:v,{},v instanceof Node?[v]:[])));
 return el("div",null,{class:"scroller"},[el("table",null,{class:"data"},[
  el("thead",null,{},[el("tr",null,{},header.map(v=>el("th",v,{scope:"col"})))]),
  el("tbody",null,{},rows.map(tr))
 ])]);
}
function chips(r){
 return el("span",r.measurement_availability==="AVAILABLE"?(r.interval?"With "+level(r)+" interval":"Measured"):
 "Unavailable",{class:"pill"+(r.measurement_availability==="AVAILABLE"?"":" warn")});
}
function filtered(dimensions){
 const rows=data.records.filter(r=> (dimensions===undefined||dimensions.includes(r.dimension))&&
  (!state.cohort||r.cohort===state.cohort)&&(!state.model||r.model===state.model||r.comparator===state.model)&&
  (!state.checkpoint||r.checkpoint_sha256===state.checkpoint)&&(!state.label||r.label===state.label)&&
  (!state.dimension||r.dimension===state.dimension)&&(!state.reference||r.reference===state.reference)&&
  (!state.estimand||r.estimand===state.estimand)&&(!state.protocol||r.protocol_sha256===state.protocol));
 return rows;
}
function filters(){
 const context=data.records.filter(r=>!state.cohort||r.cohort===state.cohort);
 const options={
  cohort:Object.entries(data.cohorts).map(([k,v])=>[k,v.name]),
  model:Object.entries(data.models).filter(([,m])=>!state.cohort||m.cohorts.includes(state.cohort)).map(([k,m])=>[k,m.name]),
  checkpoint:[...new Set(context.map(r=>r.checkpoint_sha256))].map(k=>[k,k.slice(0,12)]),
  label:[["All","Across findings"],...data.labels.map(l=>[l,l])],
  reference:[...new Set(context.map(r=>r.reference))].sort().map(v=>[v,v]),
  estimand:[...new Set(context.map(r=>r.estimand))].sort().map(v=>[v,v]),
  dimension:Object.entries(data.dimensions),
  protocol:[...new Set(context.map(r=>r.protocol_sha256))].map(v=>[v,v.slice(0,12)])
 };
 $("filters").replaceChildren(...Object.entries(options).map(([key,items])=>{
  const label=el("label",key==="label"?"Pathology":key[0].toUpperCase()+key.slice(1));
  const select=el("select",null,{"aria-label":label.textContent,id:"filter-"+key});
  select.add(new Option(key==="model"?"All eligible configurations":"All", ""));
  for(const [id,title] of items)select.add(new Option(title,id));
  if(!items.some(([id])=>id===state[key]))state[key]="";
  select.value=state[key];
  select.addEventListener("change",()=>{state[key]=select.value;offset=0;draw()});
  label.append(select);
  return label;
 }));
}
function tile(name,value,sub){return el("div",null,{class:"panel tile"},[el("small",name),el("strong",value),el("span",sub)]);}
function svg(tag,attrs={},content){
 const x=document.createElementNS("http://www.w3.org/2000/svg",tag);
 for(const [k,v] of Object.entries(attrs))x.setAttribute(k,v);
 if(content!==undefined)x.textContent=content;
 return x;
}
function forest(rows,paired=true){
 const w=680,left=paired?165:218,right=34,rowH=27,h=rows.length*rowH+46;
 const xx=paired?[-.20,.15]:[0,1];
 const map=x=>left+(w-left-right)*(x-xx[0])/(xx[1]-xx[0]);
 const chart=svg("svg",{viewBox:"0 0 "+w+" "+h,class:"chart",role:"img","aria-label":paired?"Paired confidence intervals":"Observed AUROC"});
 const ticks=paired?[-.2,-.1,0,.1]:[0,.25,.5,.75,1];
 for(const tick of ticks){
  chart.append(svg("line",{x1:map(tick),x2:map(tick),y1:6,y2:h-24,stroke:tick===0?"#6d929a":"#dbe9ee","stroke-dasharray":tick===0?"3 3":"0"}),
   svg("text",{x:map(tick),y:h-7,"text-anchor":"middle"},n(tick,2)));
 }
 for(const [i,r] of rows.entries()){
  const y=14+i*rowH, color=r.estimand==="Patient-equal"?"#a45b37":"#087e77";
  const caption=paired?r.label+(r.estimand==="Patient-equal"?" · patient-equal":""):data.models[r.model].name;
  chart.append(svg("text",{x:5,y:y+4},caption));
  if(r.interval)chart.append(svg("line",{x1:map(r.interval[0]),x2:map(r.interval[1]),y1:y,y2:y,stroke:color,"stroke-width":3}));
  if(r.point_estimate!==null){
   const a=svg("a",{href:"#inspect/"+r.evidence_id,"aria-label":caption+" "+n(r.point_estimate)});
   a.append(svg("circle",{cx:map(r.point_estimate),cy:y,r:4.6,fill:color}));
   a.append(svg("title",{},n(r.point_estimate)+" | "+interval(r)));
   chart.append(a);
  }
 }
 return chart;
}
function finding(title,body,record){
 return el("div",null,{class:"panel"},[el("h3",title),el("p",body,{class:"sub"}),values(evidenceLink(record,"Inspect evidence ↗"))]);
}
function overview(){
 const cohort=data.cohorts[state.cohort||"expanded"];
 const all=filtered();
 const pairs=all.filter(r=>r.metric==="paired AUROC difference"&&r.estimand==="Image-equal"&&r.experimental_condition==="All eligible images");
 const macro=all.find(r=>r.metric==="paired macro-AUROC difference"&&r.estimand==="Image-equal"&&r.experimental_condition==="All eligible images");
 const tested=data.records.filter(r=>r.cohort==="pilot"&&r.dimension==="discrimination"&&r.metric==="AUROC");
 const f1=tested.find(r=>r.label==="Edema"&&r.model==="mimic_ch");
 const f2=data.records.find(r=>r.cohort==="expanded"&&r.label==="Consolidation"&&r.metric==="paired AUROC difference"&&r.estimand==="Patient-equal"&&r.experimental_condition==="All eligible images");
 const f3=data.records.find(r=>r.cohort==="expanded"&&r.model==="mimic_ch"&&r.label==="Edema"&&r.metric==="balanced error"&&r.experimental_condition==="Target coverage 0.25");
 const micro=el("div",null,{class:"grid"},[
  tile("Eligible images",n(cohort.images,0),cohort.name),
  tile("Patient groups",n(cohort.patients,0),"Clustered support"),
  tile("Paired macro-AUROC",macro?n(macro.point_estimate):"—",macro?"Interval "+interval(macro):"Not available for this selection")
 ]);
 const chart=pairs.length?forest(pairs):el("p","No paired estimate matches the current selection.",{class:"sub"});
 return [micro,el("div",null,{class:"grid two"},[
  panel("Paired discrimination","mimic_ch − mimic_nb · image-equal · patient-clustered intervals",chart,
        values(anchor("Explore uncertainty ↗","#uncertainty"))),
  panel("Evidence coverage",cohort.name+" · measurement and decision states",table(["Dimension","Measured"],Object.entries(data.dimensions)
        .slice(0,10).map(([k,v])=>[v,n(all.filter(r=>r.dimension===k&&r.measurement_availability==="AVAILABLE").length,0)])))
 ]),
 el("h2","Observed limitations"),el("div",null,{class:"grid"},[
  finding("Sparse edema support","Archive001 had six positive patient groups. The available point estimate retains its missing interval.",f1),
  finding("Consolidation estimand reversal","The image-equal and patient-equal paired differences have opposite signs.",f2),
  finding("Abstention increased error","At 25% coverage, XRV mimic_ch edema balanced error was about 0.50.",f3)
 ])];
}
function recordsTable(rows){
 const page=rows.slice(offset,offset+18);
 if(!page.length)return el("p","No verified measurement matches this selection.",{class:"alert"});
 const shown=table(["Model","Finding","Measurement","Condition","Estimate","Confidence interval","Availability","Decision"],
 page.map(r=>[data.models[r.model].name,r.label,evidenceLink(r),r.experimental_condition,
  r.point_estimate===null&&r.series?"Series":sci(r.point_estimate),interval(r),chips(r),r.decision_status]));
 const back=el("button","Previous",{type:"button"}),next=el("button","Next",{type:"button"});
 back.disabled=offset===0;next.disabled=offset+18>=rows.length;
 back.onclick=()=>{offset-=18;draw()};next.onclick=()=>{offset+=18;draw()};
 return el("div",null,{},[shown,el("div",null,{class:"pager"},[back,next,el("span",n(offset+1,0)+"–"+n(Math.min(offset+18,rows.length),0)+" of "+n(rows.length,0),{class:"count"})])]);
}
function figure(f){
 const base="SCIENTIFIC_FIGURES/"+f.id;
 const related=f.evidence_ids.map(id=>records.get(id)).filter(Boolean);
 return panel(f.title,f.note,el("img",null,{src:base+".svg",alt:f.title,class:"plot-image",loading:"lazy"}),
  values(anchor("SVG",base+".svg"),anchor("PDF",base+".pdf"),anchor("PNG 300 dpi",base+".png"),
   ...(related.length?[evidenceLink(related[0],"Inspect figure evidence ↗")]:[])),
  el("details",null,{},[el("summary","Figure sources"),el("ul",null,{},related.map(r=>el("li",null,{},[evidenceLink(r,r.label+" · "+r.metric+" · "+r.experimental_condition)])))]));
}
function models(){
 return [panel("Configuration registry",null,table(["Configuration","Checkpoint SHA256","Measured cohorts","Source"],Object.entries(data.models).map(([k,m])=>
   [m.name,el("code",m.checkpoint_sha256),m.cohorts.filter(x=>x!=="fixture").map(c=>data.cohorts[c].name).join(", "),
   anchor("Publisher ↗",m.source)])))];
}
function datasets(){
 return [panel("Verified cohorts",null,table(["Cohort","Images","Patients","Protocol SHA256"],Object.values(data.cohorts)
 .map(c=>[c.name,n(c.images,0),n(c.patients,0),el("code",c.protocol_sha256||"Generated fixture")])),
 el("p","The archive001 cohort, expanded NIH test and generated drift fixture use different evidence and denominators.",{class:"sub"})),
 panel("Checkpoint lineage matrix",null,table(["Registered model","Dataset","Lineage","Evidence granularity"],
 data.lineage.map(r=>[r.model_id,r.dataset_id,r.lineage_state,r.evidence_granularity])))];
}
function cardList(){
 return Object.entries(data.models).map(([key,m])=>panel(m.name,n(data.dimensions?Object.keys(data.dimensions).length:0,0)+" evaluation families",
  values(...["html","md","json"].map(ext=>anchor(ext.toUpperCase(),"UPDATED_MODEL_AUDIT_CARDS/"+key+"/card."+ext)))));
}
function inspector(id){
 const r=records.get(id)||filtered()[0];
 if(!r)return [panel("Evidence without a match","Change the filters to find a verified record.")];
 const items=[
 ["Evidence identity",r.evidence_id],["Configuration",data.models[r.model].name],["Checkpoint",r.checkpoint_sha256],
 ["Configuration digest",r.configuration_sha256],["Dataset and cohort",r.dataset+" · "+data.cohorts[r.cohort].name],
 ["Cohort digest",r.cohort_sha256],["Experiment",r.experiment],["Dimension",data.dimensions[r.dimension]],
 ["Engineering replay",r.engineering_replay?JSON.stringify(r.engineering_replay):"—"],["Evidence category",r.limitation_category],["Limitation validation",r.limitation_validation],["Metric definition",r.metric_definition],["Estimand",r.estimand],
 ["Reference",r.reference],["Comparator",r.comparator||"—"],["Conditions",r.experimental_condition],
 ["Point estimate",sci(r.point_estimate)+" · "+r.unit],["Confidence interval",interval(r)],["Prespecified confidence level",level(r)||"—"],
 ["Support",Object.entries(r.support).map(([k,v])=>k.replaceAll("_"," ")+": "+n(v)).join(" · ")],
 ["Bootstrap",n(r.bootstrap.valid,0)+" valid / "+n(r.bootstrap.attempted,0)+" attempted"],
 ["Statistical assumptions",r.statistical_assumptions],["Multiplicity",r.multiplicity],
 ["Availability",r.measurement_availability],["Statistical sufficiency",r.statistical_sufficiency],
 ["Scientific decision eligibility",r.scientific_decision_eligibility],["Decision",r.decision_status+" · "+r.decision_reason],
 ["Protocol digest",r.protocol_sha256],["Source commit",r.source_commit],["Interpretation",r.interpretation_boundary]
 ];
 return [panel(r.label+" · "+r.metric,r.experimental_condition,el("dl",null,{class:"meta"},items.flatMap(([k,v])=>[el("dt",k),el("dd",v)]))),
 panel("Verified source evidence","Open the audit card or locate the artifact and JSON pointer in the retained evidence package.",
  table(["Artifact","Pointer","SHA256","Source verification"],r.sources.map(s=>[s.name,s.pointer||"—",el("code",s.sha256),s.ingress_status==="VERIFIED_SOURCE_BYTES"?"Bytes checked at build":"Hash reference only"])),
  values(anchor("Model Audit Card","UPDATED_MODEL_AUDIT_CARDS/"+r.model+"/card.html"),anchor("Aggregate evidence register","LIMITATION_EVIDENCE_REGISTER.json")))];
}
const dimensions={benchmark:["discrimination"],limitations:undefined,uncertainty:["uncertainty","estimand","reference"],subgroups:["subgroups","acquisition"],selective:["calibration","abstention"],ood:["ood","shortcuts","counterfactual","prompts","generalization"],attribution:["attribution"],compute:["reproducibility","efficiency"]};
const figureNames={benchmark:["discrimination","average-precision","nihtest-roc","nihtest-pr"],uncertainty:["paired-forest","reference-sensitivity","archive002-paired","archive002_chex_shard-paired"],
 subgroups:["subgroup-performance","intensity-response","support-heatmap","matched-projection-sensitivity"],selective:["edema-risk-coverage","weak-calibration","weak-brier-skill"],
 attribution:["attribution-"],compute:["device-drift","computational-profiles","ensemble-matched-time","metric-oracle-audit"]};
function draw(){
 const [page,id]=(location.hash.slice(1)||"overview").split("/");
 const next=routes.has(page)?page:"overview";
 if(route!==next){offset=0;route=next}
 for(const [key,a] of Object.entries(links))key===route?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current");
 $("crumb").textContent=routes.get(route); $("mobile-route").value=route;
 $("intro").replaceChildren(el("p","MULTIDIMENSIONAL MODEL AUDIT",{class:"eyebrow"}),
  el("h1",routes.get(route)),el("p",descriptions[route],{class:"lede"}));
 $("filters").hidden=!["overview",...Object.keys(dimensions)].includes(route);
 if(!$("filters").hidden)filters();
 let items;
 if(route==="overview")items=overview();
 else if(route==="models")items=models();
 else if(route==="datasets")items=datasets();
 else if(route==="cards")items=cardList();
 else if(route==="inspect")items=inspector(id);
 else if(route==="exports")items=[panel("Versioned aggregate package",manifest.scope,
  values(anchor("Evidence register JSON","LIMITATION_EVIDENCE_REGISTER.json"),anchor("Manifest SHA256","SCIENTIFIC_OBSERVATORY_MANIFEST.json"),
   anchor("Archive002 aggregate comparisons","ARCHIVE002_BENCHMARK_RESULTS.json"),anchor("Common-cohort results","COMMON_COHORT_BENCHMARK_RESULTS.json"),anchor("Evidence CSV","SCIENTIFIC_TABLES/evidence.csv"),anchor("Paired LaTeX table","SCIENTIFIC_TABLES/paired_label_intervals.tex"))),...data.figures.map(figure)];
 else {
  const rows=filtered(dimensions[route]);
  items=[panel("Verified evidence","Use the measurement link to inspect the support, decision eligibility and source hash.",recordsTable(rows))];
  if(route==="benchmark"){
   const cohort=state.cohort;
   const comparison=rows.filter(r=>r.cohort===cohort&&r.metric==="AUROC"&&r.label===(state.label||"Atelectasis"));
   if(comparison.length)items.unshift(panel("Same-cohort comparison",data.cohorts[cohort].name+" · "+(state.label||"Atelectasis"),forest(comparison,false)));
  }
  const ids=new Set(rows.map(r=>r.evidence_id));
  for(const f of data.figures)if((figureNames[route]||[]).some(x=>f.id.includes(x))&&f.evidence_ids.length>0&&f.evidence_ids.every(x=>ids.has(x)))items.push(figure(f));
 }
 $("content").replaceChildren(...items);
}
async function get(file){
 const response=await fetch(file,{cache:"no-store"});
 if(!response.ok)throw new Error("Evidence fetch failed");
 return response;
}
async function start(){
 for(const [id,title] of routes)$("mobile-route").add(new Option(title,id));
 $("mobile-route").addEventListener("change",event=>{location.hash=event.target.value});
 for(const group of groups){
  const nav=el("section",null,{class:"nav-group"},[el("p",group[0])]);
  for(const [key,label,icon] of group.slice(1)){
   const a=anchor("","#"+key);a.append(el("i",icon,{"aria-hidden":"true"}),document.createTextNode(label));links[key]=a;nav.append(a);
  }
  $("nav").append(nav);
 }
 const trusted=new URL(location.href).searchParams.get("manifest_sha256");
 if(!trusted||!/^[a-f0-9]{64}$/.test(trusted))throw new Error("An independently trusted manifest SHA256 is required.");
 const source=await (await get("SCIENTIFIC_OBSERVATORY_MANIFEST.json")).arrayBuffer();
 const identity=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",source)),b=>b.toString(16).padStart(2,"0")).join("");
 if(identity!==trusted)throw new Error("Release manifest differs from the trusted digest.");
 manifest=JSON.parse(new TextDecoder().decode(source));
 if(manifest.schema!=="cxr-observatory-manifest-1")throw new Error("Unsupported manifest");
 const payload=await (await get("LIMITATION_EVIDENCE_REGISTER.json")).arrayBuffer();
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",payload)),b=>b.toString(16).padStart(2,"0")).join("");
 if(digest!==manifest.files["LIMITATION_EVIDENCE_REGISTER.json"])throw new Error("Evidence SHA256 differs");
 data=JSON.parse(new TextDecoder().decode(payload));
 records=new Map(data.records.map(r=>[r.evidence_id,r]));
 if(records.size!==data.records.length||records.size!==manifest.evidence_records||data.schema!=="cxr-observatory-evidence-2")throw new Error("Evidence identity differs");
 $("integrity").textContent="SHA256 verified · "+n(data.records.length,0)+" records";
 window.addEventListener("hashchange",draw);
 draw();
}
start().catch(error=>{
 $("integrity").textContent="Evidence rejected";
 $("content").replaceChildren(panel("Unable to load verified evidence",String(error.message)));
});
