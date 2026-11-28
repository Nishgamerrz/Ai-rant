const ANSI_RE = /\x1b\[[0-9;]*m/g;
const SAFE_PROGRESS_RE = /\[[^\]]+\]\s+(reasoning is active; private model thoughts are hidden\.|Private planning continues; internal thought text stays hidden \(safe update (\d+)\)\.|preparing the structured result; raw JSON is hidden\.|Structured result is still being prepared; raw JSON stays hidden until validation \(safe update (\d+)\)\.)\s*$/i;

/** Map framed Ollama console markers to fixed, public-only chat activity. */
export function safeOllamaProgressStatus(line) {
  const match = String(line || "").replace(ANSI_RE, "").match(SAFE_PROGRESS_RE);
  if (!match) return "";
  const message = match[1].toLowerCase();
  if (message.startsWith("reasoning is active")) {
    return "Local Ollama is processing the plan; only safe progress is shown.";
  }
  if (message.startsWith("private planning continues")) {
    return `Local Ollama is still processing the plan; private reasoning remains hidden (update ${match[2]}).`;
  }
  if (message.startsWith("preparing the structured result")) {
    return "Local Ollama is preparing its structured plan; raw JSON stays hidden until validation.";
  }
  return `Local Ollama is still preparing its structured plan; raw JSON stays hidden until validation (update ${match[3]}).`;
}
