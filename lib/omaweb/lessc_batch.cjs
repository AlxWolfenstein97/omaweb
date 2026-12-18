// One lessc for many styles: Node and the LESS compiler load once, then
// compile each style asked for on stdin. A theme switch compiled 136 styles
// through 136 lessc processes; starting Node was most of the six seconds.
//
//   node lessc_batch.cjs /path/to/node_modules/less [--disable-plugin-rule]
//
// Each line in: {"id": n, "src": "/path/style.less", "out": "/path/style.css"}
// Each line out: {"id": n, "error": null | "message"}
// The source was already checked by lessc.py (no @plugin, no inline
// JavaScript, no file reads); @plugin is refused here too when this LESS
// knows how.
"use strict";
const fs = require("fs");
const readline = require("readline");

const less = require(process.argv[2]);
const options = {};
if (process.argv.includes("--disable-plugin-rule")) options.disablePluginRule = true;
options.javascriptEnabled = false;

const reply = (id, error) => process.stdout.write(JSON.stringify({id, error}) + "\n");
const describe = (e) => {
  if (!e) return "lessc failed";
  const where = e.filename ? ` in ${e.filename}` : "";
  const line = e.line ? ` on line ${e.line}, column ${e.column}` : "";
  return `${e.type || "Error"}: ${e.message || e}${where}${line}`;
};

// One at a time, in order: the caller sends the next once this one answers.
let queue = Promise.resolve();
readline.createInterface({input: process.stdin}).on("line", (line) => {
  let job;
  try {
    job = JSON.parse(line);
  } catch (e) {
    return;
  }
  queue = queue.then(async () => {
    try {
      const src = fs.readFileSync(job.src, "utf8");
      const out = await less.render(src, Object.assign({filename: job.src}, options));
      fs.writeFileSync(job.out, out.css);
      reply(job.id, null);
    } catch (e) {
      reply(job.id, describe(e).slice(0, 1200));
    }
  });
});
