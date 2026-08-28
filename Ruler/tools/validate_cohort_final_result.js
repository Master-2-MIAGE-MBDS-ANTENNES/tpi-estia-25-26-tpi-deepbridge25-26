#!/usr/bin/env node
"use strict";

const fs = require("fs");

function validate(payload) {
  const errors = [];
  if (payload?.schema_version !== "cohort_final_result_v1") errors.push("schema_version");
  if (payload?.expected_case_count !== 9) errors.push("expected_case_count");
  if (!Array.isArray(payload?.cases) || payload.cases.length !== 9) errors.push("cases must contain exactly 9 rows");
  const ids = new Set();
  for (const row of payload?.cases || []) {
    if (!row.case_id || ids.has(row.case_id)) errors.push(`duplicate_or_missing_case_id:${row.case_id || ""}`);
    ids.add(row.case_id);
    if (!["COMPLETED", "NOT_RUN"].includes(row.execution_status)) errors.push(`execution_status:${row.case_id}`);
    if (row.execution_status === "COMPLETED" && !row.result_status) errors.push(`result_status:${row.case_id}`);
    if (row.formal_status !== "PASS") {
      const formal = row.formal_measurement || {};
      if (formal.stenosis_percent !== null && formal.stenosis_percent !== undefined) errors.push(`formal_percent_without_gate:${row.case_id}`);
      if (row.result_status === "NOT_EVALUABLE" && (!Array.isArray(row.required_gates_missing) || row.required_gates_missing.length === 0)) errors.push(`missing_gate_reason:${row.case_id}`);
    }
  }
  const counts = payload.counts || {};
  if (counts.total !== 9) errors.push("counts.total");
  if (counts.completed + counts.not_run !== 9) errors.push("counts.completed_plus_not_run");
  return errors;
}

if (require.main === module) {
  const input = process.argv[process.argv.indexOf("--input") + 1];
  if (!input) throw new Error("--input is required");
  const payload = JSON.parse(fs.readFileSync(input, "utf8"));
  const errors = validate(payload);
  process.stdout.write(`${JSON.stringify({ status: errors.length ? "FAIL" : "PASS", contract: "cohort_final_result_v1", errors }, null, 2)}\n`);
  if (errors.length) process.exitCode = 1;
}

module.exports = { validate };
