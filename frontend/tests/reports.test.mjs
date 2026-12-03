import assert from "node:assert/strict";
import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import ts from "typescript";

const filename = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../src/app/reports/page.tsx",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

for (const [frameworkId, expectedPath] of [
  ["", "/api/tna"],
  ["42", "/api/tna?framework_version_id=42"],
]) {
  test(`reports request the selected TNA basis: ${expectedPath}`, async () => {
    let stateIndex = 0;
    const effects = [];
    const requests = [];
    const setters = [];
    const component = new Module(filename);
    component.filename = filename;
    component.paths = Module._nodeModulePaths(path.dirname(filename));
    const originalRequire = component.require.bind(component);
    component.require = (name) => {
      if (name === "react") return {
        ...React,
        useState(initial) {
          const index = stateIndex++;
          return [index === 6 ? frameworkId : initial, (value) => { setters[index] = value; }];
        },
        useCallback: (callback) => callback,
        useEffect: (callback) => effects.push(callback),
        useMemo: (callback) => callback(),
        useRef: (initial) => ({ current: initial }),
      };
      if (name === "../../lib/api") return {
        authenticatedFetch: async (url) => {
          requests.push(url);
          return Response.json(url.startsWith("/api/tna") ? {
            summary: { confirmed_skill_gaps: 0, assessments_needed: 0, analysis_status: "no_data" },
            department_analysis: [],
          } : []);
        },
      };
      return originalRequire(name);
    };
    component._compile(compiled, filename);
    const previousWindow = globalThis.window;
    try {
      globalThis.window = { setTimeout: (callback) => { callback(); return 1; }, clearTimeout() {} };
      component.exports.default();
      effects[0]();
      await new Promise((resolve) => setImmediate(resolve));
      assert.ok(requests.includes(expectedPath));
      assert.equal(setters[7], "");
      assert.equal(setters[8], false);
      assert.equal(setters[4].summary.analysis_status, "no_data");
    } finally {
      globalThis.window = previousWindow;
    }
  });
}
