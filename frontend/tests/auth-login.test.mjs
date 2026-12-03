import assert from "node:assert/strict";
import fs from "node:fs";
import Module from "node:module";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import ts from "typescript";
import { NextRequest } from "next/server.js";

const filename = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../src/app/api/auth/login/route.ts",
);
const compiled = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
  compilerOptions: { module: ts.ModuleKind.CommonJS },
}).outputText;
const route = new Module(filename);
route.filename = filename;
route.paths = Module._nodeModulePaths(path.dirname(filename));
route._compile(compiled, filename);
const { POST } = route.exports;

function request() {
  return new NextRequest("http://localhost:3000/api/auth/login", {
    method: "POST",
    headers: { origin: "http://localhost:3000", "content-type": "application/json" },
    body: JSON.stringify({ email: "person@example.test", password: "example" }),
  });
}

test("login reports an unreachable authentication service without exposing the error", async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => { throw new TypeError("private connection detail"); };
    const response = await POST(request());
    assert.equal(response.status, 502);
    assert.deepEqual(await response.json(), {
      detail: "Sign in could not reach the authentication service. Please retry.",
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("login reports profile connection failures and malformed successful responses", async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => Response.json({});
    const invalid = await POST(request());
    assert.equal(invalid.status, 502);

    let calls = 0;
    globalThis.fetch = async () => {
      calls += 1;
      if (calls === 1) return Response.json({ access_token: "test-token" });
      throw new TypeError("private connection detail");
    };
    const unavailable = await POST(request());
    assert.equal(unavailable.status, 502);
    assert.match((await unavailable.json()).detail, /could not reach/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("successful login still creates the session cookies", async () => {
  const originalFetch = globalThis.fetch;
  try {
    let calls = 0;
    globalThis.fetch = async () => {
      calls += 1;
      return calls === 1
        ? Response.json({ access_token: "test-token" })
        : Response.json({ user_id: 1, memberships: [] });
    };
    const response = await POST(request());
    assert.equal(response.status, 200);
    assert.equal((await response.json()).user.user_id, 1);
    assert.ok(response.cookies.get("tf_access_token"));
    assert.ok(response.cookies.get("tf_csrf_token"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});
