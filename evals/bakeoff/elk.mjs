// Reads an ELK graph as JSON on stdin and writes the laid-out graph as JSON on stdout.
// ELKJS_DIR is the folder of the elkjs package (npm install elkjs@0.12.2, licence EPL-2.0).
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";

const require = createRequire(import.meta.url);
const ELK = require(`${process.env.ELKJS_DIR}/lib/elk.bundled.js`);
const graph = JSON.parse(readFileSync(0, "utf8"));
const result = await new ELK().layout(graph);
process.stdout.write(JSON.stringify(result));
