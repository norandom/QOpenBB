import { readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { createRequire } from "node:module";
const require = createRequire(new URL("../../vendor/workspace/terminalpro/package.json", import.meta.url));
const markdown = require("markdown-it")({ html: false, linkify: false });
const text = readFileSync(0);
const key = createHash("sha256").update(text).digest("hex");
process.stdout.write(`<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Annual cash flow and valuation | QOpenBB</title>
<style>
body{background:#090e14;color:#e4edf5;font:16px/1.6 system-ui;margin:auto;max-width:980px;padding:24px}
h1,h2{line-height:1.2;color:#ffb648}h2{border-top:1px solid #405161;padding-top:24px}
a{color:#51d6dc}code,td,th{overflow-wrap:anywhere}code{color:#ffd799}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:7px;border:1px solid #324254}
th{background:#1b2836}li{margin:8px 0}header{font-weight:bold;letter-spacing:1px}
</style><header>QOPENBB &nbsp; / &nbsp; METHODS</header>
<main>${markdown.render(text.toString("utf8"))}</main>
<footer><a href="${key}.md">Source Markdown</a> · SHA-256 <code>${key}</code></footer></html>`);
