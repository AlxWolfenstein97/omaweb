// The limits on what the recoloring downloads (extension/background.js
// limitFetch and fetchQueue), against a real local server.
//   node tests/fetch-limits.mjs extension/background.js
import {readFileSync} from "node:fs";
import {createServer} from "node:http";

const src = readFileSync(process.argv[2], "utf8");
const cut = (from) => {
  const start = src.indexOf(from);
  if (start < 0) throw new Error("not found: " + from);
  let depth = 0;
  for (let i = src.indexOf(") {", start) > 0 && from.startsWith("function") ? src.indexOf(") {", start) + 2 : src.indexOf("{", start); i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}" && --depth === 0) return src.slice(start, i + 1);
  }
};
const limitFetch = (0, eval)("(" + cut("function limitFetch(") + ")");
let failed = 0;
const check = (ok, name) => { console.log((ok ? "ok  " : "FAIL ") + name); if (!ok) failed++; };
const refused = (p) => p.then(() => false, () => true);

let sent = 0, open = 0, most = 0;
const server = createServer((req, res) => {
  open++; most = Math.max(most, open);
  res.on("close", () => { open--; });
  if (req.url === "/small") { res.setHeader("content-type", "image/png"); return res.end("hello"); }
  if (req.url === "/missing") { res.statusCode = 404; return res.end("no"); }
  if (req.url === "/moved") { res.statusCode = 302; res.setHeader("location", "/small"); return res.end(); }
  if (req.url === "/declared") { res.setHeader("content-length", 50000000); return res.write("x"); }
  if (req.url === "/slow") return setTimeout(() => res.end("slow"), 60);
  if (req.url === "/stalled") return res.write("x");
  // No length given, and never an end.
  const more = () => { while (!res.destroyed && res.write(Buffer.alloc(65536))) sent += 65536; };
  res.on("drain", more); more();
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));
const at = "http://127.0.0.1:" + server.address().port;

const get = limitFetch({maxBytes: 1 << 20, maxMs: 700, atOnce: 3, maxWaiting: 10}, false);
const small = await get(at + "/small");
check(small.ok && await small.text() === "hello" && small.headers.get("content-type") === "image/png", "a normal file comes through whole");
const moved = await get(at + "/moved");
check(moved.redirected && moved.url === at + "/small", "a redirect still shows as one");
check(!(await get(at + "/missing")).ok, "a missing file still says so");
check(await refused(get(at + "/declared")), "a file that says it's too big is refused");
check(await refused(get(at + "/endless")) && sent < 16 << 20, "an endless file without a length is cut off");
const before = Date.now();
check(await refused(get(at + "/stalled")) && Date.now() - before < 3000, "a stalled download ends");
await new Promise((r) => setTimeout(r, 100));
check(open === 0, "nothing given up on keeps downloading");
most = 0;
const all = await Promise.all(Array.from({length: 12}, () => get(at + "/slow").then((r) => r.text())));
check(all.every((x) => x === "slow") && most <= 3, "only so many at once, and all of them finish");
const flood = await Promise.allSettled(Array.from({length: 40}, () => get(at + "/slow")));
check(flood.filter((x) => x.status === "fulfilled").length === 13, "a flood past the queue is refused");

// The worker's queue: one busy tab can't hold up another.
const FETCH_LIMITS = {perTab: 2, total: 3, waiting: 5};
const fetchQueue = new Function("FETCH_LIMITS", cut("const fetchQueue = {") + "; return fetchQueue;")(FETCH_LIMITS);
let ends = [], ran = [];
const job = (name) => () => new Promise((r) => { ran.push(name); ends.push(r); });
const tabA = Array.from({length: 7}, (_, i) => fetchQueue.add(1, job("a" + i)).catch(() => "refused"));
const tabB = fetchQueue.add(2, job("b"));
check(ran.join() === "a0,a1,b", "each tab gets its turn");
const late = fetchQueue.add(1, job("a7")).catch(() => "refused");
check(await late === "refused", "a tab's queue ends");
fetchQueue.drop(1);
check((await Promise.all(tabA.slice(2))).every((x) => x === "refused"), "a closed tab's waiting files are dropped");
ends.forEach((end) => end("done"));
await Promise.all([tabA[0], tabA[1], tabB]);
await new Promise((r) => setTimeout(r, 10));
check(fetchQueue.total === 0 && fetchQueue.running.size === 0 && ran.length === 3, "and the queue empties");
server.closeAllConnections(); server.close();
process.exit(failed ? 1 : 0);
