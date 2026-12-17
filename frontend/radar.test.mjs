import test from "node:test";
import assert from "node:assert/strict";
import { chromium } from "playwright-core";

test("Montpellier review and internal receipts",async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH,headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1180,height:850}});
    page.setDefaultTimeout(12000);
    const origin="http://127.0.0.1:4173";
    await page.route("**/*",route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.goto(origin);
    await page.getByText("Shortlist (2)").waitFor();
    assert.equal(await page.locator("article").count(),2);
    const first=page.locator("article").first();
    await first.locator("summary").click();
    await first.getByText(/Paris time/).waitFor();
    assert.match(await first.locator("a").getAttribute("href"),/^https:\/\/jobs\.lever\.co\//);
    await page.getByText("Needs review (1)").click();
    await page.getByText(/Terraform · required · unknown/).waitFor();
    await page.getByText("Shortlist (2)").click();
    const record=page.getByText("Record selected");
    const choices=page.locator('article input[type="checkbox"]');
    assert.equal(await record.isDisabled(),true);
    await choices.first().check();
    // A longer window produces the same two cards but invalidates the preview.
    await page.route("**/api/radar", route=>route.continue({
      postData:JSON.stringify({...route.request().postDataJSON(),days:30})
    }),{times:1});
    const rejected=page.waitForResponse(response=>response.url()===origin+"/api/radar");
    await record.click();
    assert.equal((await rejected).status(),409);
    await page.getByText(/Shortlist changed/).waitFor();
    await page.getByRole("button",{name:"Search",exact:true}).click();
    await page.getByText("Shortlist (2)").waitFor();
    assert.equal(await record.isDisabled(),true);
    await choices.first().check();
    await record.click();
    await page.getByText(/New internal receipts · 1/).waitFor();
    await record.click();
    await page.getByText(/New internal receipts · 0/).waitFor();
    await choices.first().uncheck();
    await choices.last().check();
    await record.click();
    await page.getByText(/New internal receipts · 1/).waitFor();
    await page.setViewportSize({width:375,height:780});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.getByLabel("Search job titles").fill("Consultant");
    await page.getByRole("button",{name:"Search",exact:true}).click();
    await page.getByText(/No eligible results/).waitFor();
    await page.getByLabel("Direct only").uncheck();
    await page.getByRole("button",{name:"Search",exact:true}).click();
    await page.getByText("Shortlist (1)").waitFor();
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.getByLabel("Search job titles").fill("DevOps");
    await page.getByRole("button",{name:"Search",exact:true}).click();
    await page.getByText("Unverified alerts (1)").click();
    await page.getByText("DevOps Observability").waitFor();
    assert.equal(await record.isDisabled(),true);
    assert.equal(await page.locator("article code").textContent(),"https://feed.invalid/jobs/10");
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.getByText("Shortlist (2)").click();

    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
});
