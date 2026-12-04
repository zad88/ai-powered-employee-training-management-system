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
  "../src/app/courses/page.tsx",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

const courses = [
  { id: 1, course_id: "TECH-1", course_title: "Technical course", course_category: " Technical ", course_provider: "Provider", trainer_names: null, is_active: false, course_duration_hours: 2, delivery_mode: "Online", course_cost: null, provides_certificate: false },
  { id: 2, course_id: "SOFT-1", course_title: "Soft course", course_category: "SOFT SKILLS", course_provider: "Provider", trainer_names: "Example Trainer", is_active: true, course_duration_hours: 2, delivery_mode: "Online", course_cost: null, provides_certificate: false },
  { id: 3, course_id: "OTHER-1", course_title: "Other course", course_category: "nan", course_provider: null, trainer_names: null, is_active: true, course_duration_hours: 2, delivery_mode: "Online", course_cost: null, provides_certificate: false },
];

function renderCatalogue(category, search = "") {
  let stateIndex = 0;
  const component = new Module(filename);
  component.filename = filename;
  component.paths = Module._nodeModulePaths(path.dirname(filename));
  const originalRequire = component.require.bind(component);
  component.require = (name) => {
    if (name === "react") return {
      ...React,
      useState(initial) {
        const index = stateIndex++;
        const values = { 0: courses, 3: search, 4: category, 5: false };
        return [Object.hasOwn(values, index) ? values[index] : initial, () => {}];
      },
      useCallback: (callback) => callback,
      useEffect() {},
    };
    if (name === "../../lib/api") return { authenticatedFetch() {} };
    if (name === "../../components/auth-provider") return { useAuth: () => ({ activeMembership: { role: "Employee" } }) };
    return originalRequire(name);
  };
  component._compile(compiled, filename);
  return renderToStaticMarkup(component.exports.default());
}

test("technical filtering uses saved category and retains inactive courses", () => {
  const html = renderCatalogue("technical");
  assert.match(html, /TECH-1/);
  assert.doesNotMatch(html, /SOFT-1|OTHER-1/);
  assert.match(html, /Inactive/);
});

test("soft skill filtering combines with the existing search", () => {
  const html = renderCatalogue("soft skills", "example trainer");
  assert.match(html, /SOFT-1/);
  assert.doesNotMatch(html, /TECH-1|OTHER-1/);
  assert.match(renderCatalogue("technical", "example trainer"), /No courses match these filters/);
});

test("other categories remain visible without guessing their skill type", () => {
  const html = renderCatalogue("other");
  assert.match(html, /OTHER-1/);
  assert.doesNotMatch(html, /TECH-1|SOFT-1/);
  assert.match(renderCatalogue("all"), /TECH-1.*SOFT-1.*OTHER-1/);
});
