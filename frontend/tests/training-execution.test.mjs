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
  "../src/app/training-execution/page.tsx",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

function elements(node, predicate) {
  if (Array.isArray(node)) return node.flatMap((item) => elements(item, predicate));
  if (!React.isValidElement(node)) return [];
  return [
    ...(predicate(node) ? [node] : []),
    ...elements(node.props.children, predicate),
  ];
}

test("enrolment form selects an approved plan course and sends its ID", async () => {
  const requests = [];
  let stateIndex = 0;
  const values = {
    0: [{ id: 12, employee_id: "0012", full_name: "Employee" }],
    1: [
      { id: 1, course_title: "Approved course" },
      { id: 2, course_title: "Other course" },
    ],
    2: [
      { session_id: 20, course_id: 1, session_status: "Scheduled", start_datetime: "2030-01-01", registration_deadline: "2029-12-01" },
      { session_id: 21, course_id: 2, session_status: "Scheduled", start_datetime: "2030-01-01", registration_deadline: "2029-12-01" },
    ],
    4: [
      { plan_id: 1, employee_id: 12, plan_status: "Approved", approval_status: "Approved" },
      { plan_id: 2, employee_id: 12, plan_status: "Draft", approval_status: "Pending" },
    ],
    5: [{ plan_course_id: 11, course_id: 1, sequence_order: 1 }],
    6: "1",
    7: "11",
    12: "12",
    13: "20",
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
        return [Object.hasOwn(values, index) ? values[index] : initial, () => {}];
      },
      useCallback: (callback) => callback,
      useEffect: () => {},
    };
    if (name === "../../components/auth-provider") return {
      useAuth: () => ({ activeMembership: { role: "Manager", employee_id: 11 } }),
    };
    if (name === "../../lib/api") return {
      authenticatedFetch: async (url, options) => {
        requests.push({ url, options });
        return Response.json(options?.method === "POST" ? {} : []);
      },
    };
    return originalRequire(name);
  };
  component._compile(compiled, filename);
  const tree = component.exports.default();
  const form = elements(tree, (item) =>
    item.type === "form" && elements(item, (child) => child.type === "select").length === 4,
  )[0];
  assert.ok(form);
  const selects = elements(form, (item) => item.type === "select");
  assert.deepEqual(elements(selects[1], (item) => item.type === "option").map((item) => item.props.value), ["", 1]);
  assert.deepEqual(elements(selects[3], (item) => item.type === "option").map((item) => item.props.value), ["", 20]);
  await form.props.onSubmit({ preventDefault() {} });
  const submitted = requests.find((item) => item.url === "/api/enrollments/" && item.options?.method === "POST");
  assert.deepEqual(JSON.parse(submitted.options.body), {
    employee_id: 12,
    session_id: 20,
    plan_course_id: 11,
  });
});
