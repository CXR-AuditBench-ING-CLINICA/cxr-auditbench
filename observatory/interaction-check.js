async (page) => {
 const verify=async (signal,message)=>{if(!await signal)throw Error(message)};
 const start=new URL(page.url());
 await page.goto(start.origin+"/?manifest_sha256="+start.searchParams.get("manifest_sha256")+"#overview");
 await page.reload();
 await page.getByText(/SHA256 verified/).waitFor();
 await verify(page.getByText("25,530",{exact:true}).isVisible(),"Expanded count missing");
 await verify(page.getByText("2,792",{exact:true}).isVisible(),"Expanded patient support missing");
 await page.setViewportSize({width:1440,height:1000});
 await page.getByText("-0.0079",{exact:true}).waitFor();
 await page.mouse.move(1430,20);
 await page.screenshot({path:"validation/observatory-desktop.png",fullPage:true});
 await page.locator("nav a[href='#benchmark']").click();
 await page.locator("#filter-cohort").selectOption("pilot");
 await verify(page.locator("#filter-model option").count().then(x=>x===7),"All six pilot models must be selectable");
 await page.locator("#filter-model").selectOption("mimic_ch");
 await page.locator("#filter-label").selectOption("Edema");
 const point=await page.locator("#content table a").filter({hasText:/^AUROC$/}).first();
 await point.click();
 await page.getByText("INSUFFICIENT_SUPPORT",{exact:true}).waitFor();
 await page.getByText("Scientific decision eligibility",{exact:true}).waitFor();
 await verify(page.getByText("AVAILABLE",{exact:true}).isVisible(),"A measured point was treated as unavailable");
 await page.screenshot({path:"validation/observatory-inspector.png",fullPage:true});
 await page.locator("nav a[href='#benchmark']").click();
 await page.locator("#filter-cohort").selectOption("expanded");
 await verify(page.locator("#filter-model option").count().then(x=>x===3||x===7),"Unexpected expanded NIH configurations");
 if(await page.locator("#filter-cohort option[value='prompt_holdout']").count()){
   const register=await page.evaluate(async()=>await (await fetch("LIMITATION_EVIDENCE_REGISTER.json")).json());
   const model="chexzero_published_ensemble_10", cohort="prompt_holdout";
   await page.locator("#filter-cohort").selectOption(cohort);
   const options=await page.locator("#filter-model option").evaluateAll(list=>list.map(item=>item.value).filter(Boolean).sort());
   if(JSON.stringify(options)!==JSON.stringify([...register.cohorts[cohort].models].sort())||!options.includes(model))
     throw Error("Prompt holdout registry and model filter disagree");
   await page.locator("#filter-model").selectOption(model);
   await page.locator("nav a[href='#subgroups']").click();
   const evidence=register.records.find(r=>r.cohort===cohort&&r.model===model&&r.dimension==="acquisition"&&r.label==="Edema");
   await page.locator("#content a[href='#inspect/"+evidence.evidence_id+"']").waitFor();
   await page.locator("#filter-model").selectOption("");
   await page.locator("#filter-cohort").selectOption("expanded");
 }
 await page.locator("nav a[href='#uncertainty']").click();
 await page.locator("#filter-model").selectOption("");
 await page.locator("#filter-label").selectOption("");
 await page.locator("#filter-cohort").selectOption("archive002");
 await page.getByText("With 99% interval").first().waitFor();
 await page.locator("#filter-cohort").selectOption("expanded");
 for(const [route,heading] of [
  ["models","Model Intelligence"],["datasets","Dataset and Lineage"],["limitations","Limitation Evidence"],
  ["uncertainty","Statistical Uncertainty"],["subgroups","Subgroups and Acquisition"],
  ["selective","Calibration and Selective Prediction"],["ood","OOD, Shortcuts and Counterfactuals"],
  ["attribution","Attribution and Localization"],["compute","Computational Reliability"],
  ["cards","Model Audit Cards"],["exports","Research Exports"]
 ]){
   await page.locator("nav a[href='#"+route+"']").click();
   await page.getByRole("heading",{name:heading,exact:true}).waitFor();
 }
 await page.locator("nav a[href='#cards']").click();
 await page.getByRole("heading",{name:"Model Audit Cards",exact:true}).waitFor();
 await verify(page.locator("#content a[href$='card.html']").count().then(x=>x===6),"Six versioned cards required");
 await page.locator("nav a[href='#overview']").click();
 await page.locator("#filter-model").selectOption("");
 await page.locator("#filter-label").selectOption("");
 await page.setViewportSize({width:390,height:844});
 await page.locator("#mobile-route").selectOption("overview");
 await verify(page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),"Mobile document overflows width");
 await page.screenshot({path:"validation/observatory-mobile.png",fullPage:true});
 await page.route("**/LIMITATION_EVIDENCE_REGISTER.json",route=>route.fulfill({status:200,contentType:"application/json",body:"{}"}));
 await page.reload();
 await page.getByText("Evidence rejected",{exact:true}).waitFor();
 await page.unroute("**/LIMITATION_EVIDENCE_REGISTER.json");
 await page.goto(start.origin+"/?manifest_sha256="+"0".repeat(64));
 await page.getByText("Evidence rejected",{exact:true}).waitFor();
 await page.goto(start.origin+"/?manifest_sha256="+start.searchParams.get("manifest_sha256"));
 await page.getByText(/SHA256 verified/).waitFor();
 return {status:"PASS",navigation:14,corruptionRejected:true,nullSupportPreserved:true,cohortCompatibility:true,responsive:true};
}
