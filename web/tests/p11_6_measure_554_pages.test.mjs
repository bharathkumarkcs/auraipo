import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const React = require("react");
const ReactDOMServer = require("react-dom/server");

const WEB_ROOT = path.resolve(import.meta.dirname, "..");

function loadTsxComponent(relPath) {
  const fullPath = path.join(WEB_ROOT, relPath);
  const source = fs.readFileSync(fullPath, "utf8");
  const transpiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX,
      esModuleInterop: true,
    },
    fileName: fullPath,
  });
  const mod = { exports: {} };
  const fn = new Function("require", "module", "exports", transpiled.outputText);
  const localRequire = (spec) => {
    if (spec.startsWith("../lib/virtual-pages")) {
      return loadTsxComponent("lib/virtual-pages.ts");
    }
    return require(spec);
  };
  fn(localRequire, mod, mod.exports);
  return mod.exports;
}

function countDomElements(html) {
  // Count every opening HTML/SVG tag in rendered markup (excluding closing tags)
  const matches = html.match(/<[a-zA-Z][a-zA-Z0-9-]*(?=[\s>])/g);
  return matches ? matches.length : 0;
}

test("Task 6: 554-page viewer renders bounded DOM nodes even with 554 fake pages", () => {
  const { VirtualizedPageViewer } = loadTsxComponent("components/VirtualizedPageViewer.tsx");

  // Generate 554 fake page field records (one per page 1..554)
  const fake554Fields = Array.from({ length: 554 }, (_, idx) => {
    const pageNum = idx + 1;
    return {
      id: `fld-fake-${pageNum}`,
      origin: "SYNTHETIC",
      key: `synthetic.field_${pageNum}`,
      group: "Fake Pages",
      label: `Fake Field Page ${pageNum}`,
      status: "AGREED",
      badge: "FACT",
      printedValue: `${pageNum}.00`,
      canonicalValue: `${pageNum}`,
      unit: "INR",
      period: "FY25",
      basis: "restated",
      scope: "consolidated",
      confidence: "0.99",
      pageNumber: pageNum,
      bbox: { x: 100, y: 200, w: 500, h: 80 },
      candidates: [],
    };
  });

  const results = {};
  for (const currentPage of [1, 277, 554]) {
    const el = React.createElement(VirtualizedPageViewer, {
      currentPage,
      totalPages: 554,
      onPageChange: () => {},
      fields: fake554Fields,
      selectedField: fake554Fields[currentPage - 1],
    });
    const html = ReactDOMServer.renderToStaticMarkup(el);
    const totalDomNodes = countDomElements(html);
    const thumbButtons = (html.match(/role="option"/g) ?? []).length;
    results[currentPage] = { totalDomNodes, thumbButtons };

    assert.ok(
      thumbButtons <= 7,
      `Expected <= 7 rendered thumbnail buttons for 554 pages, got ${thumbButtons}`,
    );
    assert.ok(
      totalDomNodes < 60,
      `Expected bounded DOM nodes (< 60) for 554 pages, got ${totalDomNodes}`,
    );
  }

  console.log("554-page viewer DOM measurement:", JSON.stringify(results));
});
