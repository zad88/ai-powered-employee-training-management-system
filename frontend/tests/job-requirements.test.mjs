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
  "../src/app/job-requirements/page.tsx",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
}).outputText;

function elements(node, predicate) {
  if (Array.isArray(node)) return node.flatMap((item) => elements(item, predicate));
  if (!React.isValidElement(node)) return [];
  return [...(predicate(node) ? [node] : []), ...elements(node.props.children, predicate)];
}

test("imported profile requirement is explicitly mapped to a pending job requirement", async () => {
  let stateIndex = 0;
  const requests = [];
  const values = {
    2: [{ job_title: "Engineer", employee_count: 1 }],
    3: [{ id: 1, framework_name: "Framework", version_label: "1", status: "Published" }],
    4: "1",
    5: {
      framework: { id: 1 },
      scales: [{ id: 1, levels: [{ id: 4, scale_id: 1, level_code: "L2" }] }],
      competencies: [{ id: 3, scale_id: 1, competency_name: "Communication", competency_kind: "Soft", category: null }],
      profiles: [{ profile_name: "Source title", requirements: [
        { id: 7, competency_id: 3, minimum_level_id: 4, minimum_level_code: "L2", source_sheet: "Titles", source_row: 3, is_enabled: true },
      ] }],
    },
    21: "7",
    22: "Engineer",
    23: "Unspecified",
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
      useMemo: (callback) => callback(),
      useEffect: () => {},
    };
    if (name === "../../components/auth-provider") return {
      useAuth: () => ({ activeMembership: { role: "Training Manager", company_id: 1 } }),
    };
    if (name === "../../lib/api") return {
      authenticatedFetch: async (url, options) => {
        requests.push({ url, options });
        return Response.json(url === "/api/tna" ? { position_analysis: [] } : []);
      },
    };
    return originalRequire(name);
  };
  component._compile(compiled, filename);
  const wrapper = component.exports.default();
  const tree = wrapper.type();
  const form = elements(tree, (item) =>
    item.type === "form" && elements(item, (child) => child.type === "select").length === 3,
  )[0];
  assert.ok(form);
  const options = elements(form, (item) => item.type === "option");
  assert.ok(options.some((item) => item.props.value === 7));
  await form.props.onSubmit({ preventDefault() {} });
  const submitted = requests.find((item) => item.url === "/api/job-skills/from-profile");
  assert.deepEqual(JSON.parse(submitted.options.body), {
    profile_requirement_id: 7,
    job_title: "Engineer",
    importance: "Unspecified",
  });
});
