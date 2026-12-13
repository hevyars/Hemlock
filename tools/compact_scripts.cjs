const { deepEqual, equal } = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const Module = require("node:module");

const scripts = JSON.parse(readFileSync(0, "utf8"));
const parserPath = "internal/deps/acorn/acorn/dist/acorn";
const bundledParser = process.binding("natives")[parserPath];

if (bundledParser) {
    // Use Node's bundled parser when available to keep the build dependency-free.
    const parser = new Module(parserPath);
    parser._compile(bundledParser, parserPath);
    const { parse } = parser.exports;
    const tokenize = (source, tokens) => parse(source, { ecmaVersion: "latest", onToken: tokens });
    const tokenText = (source, tokens) => tokens.map(token => [token.type.label, source.slice(token.start, token.end)]);
    const omitOffsets = (key, value) => (key === "start" || key === "end" ? undefined : value);

    for (const [name, source] of Object.entries(scripts)) {
        const tokens = [];
        const ast = tokenize(source, tokens);
        let cursor = 0;
        let previous = "";
        let compact = "";
        for (const token of tokens) {
            const current = source.slice(token.start, token.end);
            const gap = source.slice(cursor, token.start);
            const pair = previous.slice(-1) + current[0];
            const joinsWords = /[\w$\u0080-\uFFFF]$/.test(previous) && /^[\w$\u0080-\uFFFF]/.test(current);
            const joinsOperators = ["++", "--", "//", "/*", "?."].includes(pair);
            compact += (/^[ \t]+$/.test(gap) && !joinsWords && !joinsOperators ? "" : gap) + current;
            cursor = token.end;
            previous = current;
        }

        try {
            const compactTokens = [];
            const compactAst = tokenize(compact, compactTokens);
            deepEqual(tokenText(compact, compactTokens), tokenText(source, tokens));
            equal(JSON.stringify(compactAst, omitOffsets), JSON.stringify(ast, omitOffsets));
            scripts[name] = compact;
        } catch {
            // Keep the input when removing whitespace changes how the script is parsed.
        }
    }
}

async function finish() {
    // XML callbacks and other Panorama scripts reference top-level names.
    let terser;
    const bundle = require("node:path").join(__dirname, "../build/terser.mjs");
    if (require("node:fs").existsSync(bundle)) {
        const digest = require("node:crypto").createHash("sha256").update(readFileSync(bundle)).digest("hex");
        equal(digest, "ac4c20a115313612e52b93153165861ec710d2ec0329f27b968110d53df9c116");
        await import(require("node:url").pathToFileURL(bundle));
        terser = globalThis.Terser;
    } else {
        try {
            terser = require("terser");
        } catch (error) {
            if (error.code !== "MODULE_NOT_FOUND") throw error;
        }
    }
    if (terser) {
        for (const [name, source] of Object.entries(scripts)) {
            const { code } = await terser.minify(source, {
                compress: { passes: 2, toplevel: false, unsafe: false, directives: false },
                mangle: { toplevel: false, properties: false },
                format: { comments: false, inline_script: false }
            });
            new (require("node:vm").Script)(code, { filename: name });
            if (Buffer.byteLength(code) < Buffer.byteLength(source)) scripts[name] = code;
        }
    }
    process.stdout.write(JSON.stringify(scripts));
}

finish().catch(error => { console.error(error); process.exitCode = 1; });
