'use strict';
const {readFileSync,writeFileSync,existsSync,renameSync}=require('node:fs');
const {build,tradeWindow}=require('./model.js');
process.chdir(__dirname);
const read=path=>JSON.parse(readFileSync(path,'utf8').replace(/^\uFEFF/,''));
const report=build(read('../data/latest.json'), read('quotes.json'), read('../data/disposition_risk.json'));
const {date,stats}=report;
if (!tradeWindow(date) || stats.checked<1 || stats.checked<stats.liquid*0.75 ||
    (existsSync('report.json') && read('report.json').date>date)) {
  throw Error('拒絕覆蓋上次結果，日期或日 K 覆蓋不足。'+JSON.stringify(stats));
}
console.log(date,stats,'TW50',report.market.ready,'00632R',!!report.etf);
if (!report.market.ready || !report.etf || !stats.normal) {
  console.warn('::warning::部分資料缺少。缺少臺灣 50 或風險名單時不開放個股候選。');
}
writeFileSync('report.tmp',JSON.stringify(report)+'\n');
renameSync('report.tmp','report.json');
