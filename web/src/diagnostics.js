// The text a researcher can send to whoever supports the program when something goes wrong: what ran where, the state of the page, and the current model.
// It contains the current model, so it should be read before it is sent.
export function diagnosticsText({ health, healthError, model, validation, run, projectCount, env, now = new Date() }) {
  const lines = [
    "Epidemic Model Studio: diagnostics",
    `Time: ${now.toISOString()}`,
    `Address: ${env.href}`,
    `Browser: ${env.userAgent}`,
    `Window: ${env.width} x ${env.height}`,
    health ? `Engine: ${health.engine_version} (schema ${health.schema})` : `Engine: not reachable (${healthError || "no answer"})`,
    `Saved projects in this browser: ${projectCount}`,
    `Model: ${model.name || "(unnamed)"}; ${model.compartments.length} compartments, ${model.flows.length} flows`,
    `Check of the model: ${validation.status}${validation.error ? ` (${validation.error})` : ""}${validation.warnings && validation.warnings.length ? `; ${validation.warnings.length} warning(s)` : ""}`,
    `Analysis: ${run.phase}${run.error ? ` (${run.error})` : ""}${run.id ? `; job ${run.id}` : ""}`,
    "",
    "Model (JSON):",
    JSON.stringify({ schema: "epimodel-model/2", model }, null, 1),
  ];
  return lines.join("\n");
}
