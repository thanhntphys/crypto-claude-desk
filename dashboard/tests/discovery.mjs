import test from "node:test";
import assert from "node:assert/strict";
import { views, select, records, market } from "../src/lib/discovery.ts";
test("discovery table filters and sorts numeric values, nulls last",()=>{
  const rows=[{symbol:"ETH"},{symbol:"ETH",features:{rvol:2}},{symbol:"BTC"},{symbol:"ETH",features:{rvol:10}}];
  assert.deepEqual(select(rows,"eth","features.rvol",false),[rows[3],rows[1],rows[0]]);
  assert.ok(market.includes("probabilities.up10"));
  assert.ok(Object.keys(views).length>=21);
});
test("persisted experiment expands by strategy",()=>{
  const [row]=records([{results:{momentum:{samples:23}},cohort:true}],"backtest");
  assert.equal(row.samples,23);
  assert.equal(row.strategy,"momentum");
  assert.equal(row.cohort,true);
});
