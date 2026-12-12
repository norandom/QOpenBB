import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { decode, validate } from "../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/snapshot.ts";

const directory = resolve(process.argv[2] ?? "artifacts/sap-native/final");
const read = file => JSON.parse(readFileSync(resolve(directory, file), "utf8"));
const { endpoint } = read("widgets.json").sap_annual_review;
const envelope = read(endpoint);
const snapshot = await decode(envelope, endpoint);
assert.equal(snapshot.lines.flatMap(line => line.points).filter(p => p.delta).length, 8);
assert.equal(snapshot.checks[0].restated, 6134);
assert.equal(snapshot.checks[1].restated, 5207);
assert.equal(snapshot.checks[2].total, 1695);
await assert.rejects(decode(envelope, "annual.json"));
await assert.rejects(decode({ ...envelope, payload: envelope.payload + " " }, endpoint));

function corrupt(change) {
  const data = structuredClone(snapshot);
  change(data);
  assert.throws(() => validate(data));
}

corrupt(data => data.lines.pop());
corrupt(data => { data.lines[1] = data.lines[0]; });
corrupt(data => { data.lines[2].points[0].provider++; });
corrupt(data => { data.checks[0].sum_difference++; });
corrupt(data => { data.checks[0].components.net_income_taxes_paid++; });
corrupt(data => { data.checks[1].cash++; });
corrupt(data => { data.checks[1].restated++; });
corrupt(data => { data.runs[1].year++; });
corrupt(data => { data.runs[0].rules = []; });
corrupt(data => { data.runs[2].status = "verified"; });
for (const name of ["owc_trade_receivables_open", "owc_contract_liabilities_open"]) {
  corrupt(data => {
    const point = data.lines.find(row => row.id === name).points[1];
    point.provider++;
    point.report++;
  });
}
corrupt(data => { data.runs[1].rules[0].status = "pass"; });
corrupt(data => { data.runs[0].rules[0].input_ids = []; });
corrupt(data => { data.runs[3].rules = data.runs[0].rules; });
console.log("Verified frozen SAP projection and rejection of 17 inconsistent inputs.");
