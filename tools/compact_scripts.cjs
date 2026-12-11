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

process.stdout.write(JSON.stringify(scripts));
