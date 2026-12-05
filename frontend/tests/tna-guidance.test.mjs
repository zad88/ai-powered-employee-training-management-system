import assert from "node:assert/strict";
import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import ts from "typescript";

const filename = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../src/app/tna/page.tsx");
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

function elements(node, predicate) {
  if (Array.isArray(node)) return node.flatMap((item) => elements(item, predicate));
  if (!React.isValidElement(node)) return [];
  return [...(predicate(node) ? [node] : []), ...elements(node.props.children, predicate)];
}

test("AI guidance submits only selected courses and displays provider errors", async () => {
  let stateIndex = 0;
  const setters = {};
  const requests = [];
  const values = {
    0: {
      summary: { active_employees: 1, positions_analysed: 1, confirmed_skill_gaps: 1, assessments_needed: 0, employees_without_approved_requirements: 0, analysis_status: "complete" },
      position_analysis: [], department_analysis: [],
    },
    2: "42",
    4: [{
      employee_id: 12, employee_code: "EMP-12", employee_name: "Example",
      skill_name: "Skill", courses: [{ id: 8, title: "Course", provider: null, duration_hours: 2 }],
    }],
    5: "complete",
    8: { 12: [8] },
    14: false,
  };
  const component = new Module(filename);
  component.filename = filename;
  component.paths = Module._nodeModulePaths(path.dirname(filename));
  const originalRequire = component.require.bind(component);
  component.require = (name) => {
    if (name === "react") return {
      ...React,
      useState(initial) {
        const index = stateIndex++;
        return [Object.hasOwn(values, index) ? values[index] : initial, (value) => { setters[index] = value; }];
      },
      useCallback: (callback) => callback,
      useEffect() {},
    };
    if (name === "../../components/auth-provider") return { useAuth: () => ({ activeMembership: { role: "Manager" } }) };
    if (name === "../../lib/api") return {
      authenticatedFetch: async (url, options) => {
        requests.push({ url, options });
        return Response.json({ detail: "AI guidance unavailable" }, { status: 502 });
      },
    };
    return originalRequire(name);
  };
  component._compile(compiled, filename);
  const tree = component.exports.default();
  const button = elements(tree, (item) => item.type === "button" && item.props.children === "Explain and prioritize selected courses")[0];
  assert.ok(button);
  assert.equal(button.props.disabled, false);
  button.props.onClick();
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests[0].url, "/api/tna/course-recommendations/ai-guidance");
  assert.deepEqual(JSON.parse(requests[0].options.body), {
    employee_id: 12, framework_version_id: 42, course_ids: [8],
  });
  assert.equal(setters[13], "AI guidance unavailable");
  assert.equal(setters[12], false);
});
