// Read only the publicly displayed stock table, following its normal Next links.
const { homedir } = require('node:os');
const { join } = require('node:path');
const { writeFileSync } = require('node:fs');

async function readPages(page) {
  const table = page.getByRole('table').filter({has: page.getByRole('link',{name:'证券代码',exact:true})});
  const codes = table.getByRole('link',{name:/^[0-9]{6}$/});
  const next = page.getByRole('link',{name:'>',exact:true});
  await codes.first().waitFor({timeout:20000});
  const numbering = (await page.getByRole('link',{name:/^[0-9]{1,3}$/}).allTextContents())
    .map(x=>Number(x.trim())).filter(Number.isInteger);
  const last = Math.max(1,...numbering);
  if (last > 120 || (last === 1 && await next.count())) throw Error('无法核对北交所总页数');
  const pages = [];
  let previous = '';
  for (let n=1;n<=last;n++) {
    const rows=await table.getByRole('row').evaluateAll(rs=>rs.slice(1).map(r=>[r.cells[0].innerText.trim(),r.cells[1].innerText.trim()]));
    if (!rows.length || (n<last && rows.length!==20) || rows.length>20) throw Error('北交所可见页不完整');
    for (const [code,name] of rows) {
      if (!/^[0-9]{6}$/.test(code)||!name||code<=previous) throw Error('北交所代码、名称或页序异常');
      previous=code;
    }
    pages.push(rows);
    if (n===last) {
      if (await next.count()) throw Error('北交所末页仍有下一页');
    } else {
      if (await next.count()!==1) throw Error('北交所缺少下一页');
      await next.click({timeout:8000});
      await table.getByRole('link',{name:rows[0][0],exact:true}).waitFor({state:'hidden',timeout:12000});
      await codes.first().waitFor({timeout:12000});
    }
  }
  return pages;
}

async function main() {
  const mod=process.env.WOLF_PLAYWRIGHT_MODULE || join(homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
  const {chromium}=require(mod);
  const browser=await chromium.launch({channel:'chrome',chromiumSandbox:true,headless:true});
  try {
    const page=await browser.newPage();
    const url='https://www.bse.cn/nq/listedcompany.html';
    const response=await page.goto(url,{waitUntil:'domcontentloaded',timeout:30000});
    if (!response?.ok() || page.url()!==url) throw Error('北交所名录不可用；HTTP '+(response?.status() ?? '无响应'));
    const pages=await readPages(page);
    writeFileSync(process.argv[2],JSON.stringify(pages),{flag:'wx',mode:0o600});
  } finally {await browser.close();}
}
if (require.main===module) main().catch(e=>{console.error(e.message);process.exitCode=1});
module.exports={readPages};
