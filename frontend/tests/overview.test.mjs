import assert from "node:assert/strict";
import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

const filename = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../src/app/page.tsx",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

function renderOverview(role) {
  const component = new Module(filename);
  component.filename = filename;
  component.paths = Module._nodeModulePaths(path.dirname(filename));
  const originalRequire = component.require.bind(component);
  component.require = (name) => {
    if (name === "../components/auth-provider") {
      return { useAuth: () => ({ activeMembership: { role } }) };
    }
    if (name === "next/link") {
      return { __esModule: true, default: ({ href, children, ...props }) => React.createElement("a", { href, ...props }, children) };
    }
    return originalRequire(name);
  };
  component._compile(compiled, filename);
  return renderToStaticMarkup(React.createElement(component.exports.default));
}

test("training manager overview links to available pages and distinguishes planned agents", () => {
  const html = renderOverview("Training Manager");
  for (const href of ["/client-imports", "/employees", "/courses", "/training-plans", "/training-execution", "/reports", "/framework-assessments"]) {
    assert.match(html, new RegExp(`href="${href}"`));
  }
  assert.doesNotMatch(html, /Next to implement/);
  assert.match(html, /Training Execution Agent.*?execution page is available, but its agent has not been implemented/);
  assert.match(html, /Reporting Agent.*?reports page is available, but its agent has not been implemented/);
});

test("role dashboards link to available scoped reports and training", () => {
  assert.match(renderOverview("Director"), /href="\/reports"[^>]*>.*?Training reports/);
  assert.match(renderOverview("Manager"), /href="\/reports"[^>]*>.*?Team training progress/);
  assert.match(renderOverview("Employee"), /href="\/training-execution"[^>]*>.*?My assigned training/);
});
