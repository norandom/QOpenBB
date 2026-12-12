import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { decodeRelease, validateRelease, sha } from "../../vendor/workspace/terminalpro/src/components/Widgets/EquityAnalysis/snapshot.ts";

const file = process.argv[2];
const envelope = JSON.parse(readFileSync(file, "utf8"));
const release = await decodeRelease(envelope, basename(file));
const read = extension => readFileSync(join(dirname(file),release.guide+extension),"utf8");
assert.equal(await sha(read(".md")), release.guide);
assert.equal(await sha(read(".html")), release.renderedGuide);
for (const id of release.methods) assert.ok(read(".md").includes("`"+id+"`"));
const partial = structuredClone(release);
const [missing, fractional] = partial.reviews[2].lines[0].points;
missing.provider = null;
missing.delta = null;
fractional.provider = -0.5;
fractional.delta = -0.5 - fractional.report;
assert.equal(validateRelease(partial).reviews[2].lines[0].points[0].delta, null);
function invalid(change) {
  const copy = structuredClone(release);
  change(copy);
  assert.throws(()=>validateRelease(copy));
}
invalid(data=>data.reviews.reverse());
invalid(data=>data.methods.pop());
invalid(data=>{data.reviews[2].periodEnds[0]="2024-12-31";});
invalid(data=>{data.reviews[0].standard="US GAAP";});
invalid(data=>{data.reviews[1].unit="EUR m";});
invalid(data=>{data.reviews[1].lines[0].points[0].provider++;});
invalid(data=>{data.reviews[2].lines[0].points[0].url=data.reviews[1].lines[0].points[0].url;});
invalid(data=>{data.reviews[2].runs[1].year++;});
invalid(data=>{data.reviews[2].runs[0].rules[0].status="pass";});
await assert.rejects(decodeRelease({...envelope,payload:envelope.payload+" "},basename(file)));
console.log("Three issuer views, method hashes, and ten rejection checks passed.");
