const nodeLabels = {
  schema_understanding: "Understand schema",
  ambiguity: "Check ambiguity",
  ask_for_clarification: "Ask clarification",
  sql_generator: "Generate SQL",
  sql_reviewer: "Review SQL",
  sql_executor: "Run query",
  response_generator: "Write answer",
  review_failure: "Review failed",
};

document.addEventListener("submit", async (event) => {
    const form = event.target.closest("form[data-stream]");
    if (!form) return;
    event.preventDefault();
    const button = form.querySelector("button[type='submit']");
    const panel = document.querySelector("#workflow-panel");
    const graph = document.querySelector("#workflow-graph");
    const status = document.querySelector("#workflow-status");
    const output = document.querySelector("#stream-result");
    const visited = new Set();
    panel.hidden = false;
    graph.replaceChildren();
    output.replaceChildren();
    status.textContent = "Starting workflow…";
    if (button) { button.disabled = true; button.textContent = form.dataset.busyLabel; }

    const draw = (active = "") => {
      graph.replaceChildren();
      Object.entries(nodeLabels).forEach(([key, label], index) => {
        const item = document.createElement("div");
        item.className = `workflow-node${visited.has(key) ? " is-done" : ""}${active === key ? " is-active" : ""}`;
        item.setAttribute("role", "listitem");
        item.textContent = `${visited.has(key) ? "✓ " : ""}${label}`;
        graph.append(item);
        if (index < Object.keys(nodeLabels).length - 1) {
          const arrow = document.createElement("span");
          arrow.className = "workflow-arrow";
          arrow.setAttribute("aria-hidden", "true");
          arrow.textContent = "→";
          graph.append(arrow);
        }
      });
    };

    try {
      const isClarification = form.dataset.stream === "clarification";
      const endpoint = isClarification
        ? `/api/threads/${encodeURIComponent(form.dataset.threadId)}/clarification/stream`
        : "/api/queries/stream";
      const field = isClarification ? "answer" : "user_input";
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [field]: new FormData(form).get(field) }),
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(error.detail || "Could not start the workflow.");
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const events = buffer.split("\n\n");
        buffer = events.pop();
        for (const eventText of events) {
          const line = eventText.split("\n").find((part) => part.startsWith("data: "));
          if (!line) continue;
          const message = JSON.parse(line.slice(6));
          if (message.type === "node") {
            visited.add(message.node);
            draw(message.node);
            status.textContent = `${nodeLabels[message.node] || message.node} is running…`;
          } else if (message.type === "result") {
            draw();
            renderResult(output, message.result);
            status.textContent = message.result.status === "awaiting_clarification"
              ? "Waiting for clarification"
              : message.result.status === "failed" ? "Workflow failed" : "Workflow complete";
          }
        }
      }
    } catch (error) {
      status.textContent = error.message;
      status.classList.add("stream-error");
    } finally {
      if (button) button.disabled = false;
    }
});

function renderResult(container, result) {
  const section = document.createElement("div");
  section.className = "stream-summary";
  if (result.status === "completed") {
    const answer = document.createElement("p");
    answer.className = "answer";
    answer.textContent = result.final_response || "";
    section.append(answer);
  } else if (result.status === "awaiting_clarification") {
    const question = document.createElement("p");
    question.textContent = result.question || "Please clarify your request.";
    const form = document.createElement("form");
    form.className = "query-form";
    form.action = `/threads/${encodeURIComponent(result.thread_id)}/clarification`;
    form.method = "post";
    form.dataset.stream = "clarification";
    form.dataset.threadId = result.thread_id;
    form.dataset.busyLabel = "Continuing…";
    const label = document.createElement("label");
    label.htmlFor = "stream-answer";
    label.textContent = "Your clarification";
    const input = document.createElement("input");
    input.id = "stream-answer";
    input.name = "answer";
    input.maxLength = 2000;
    input.required = true;
    const button = document.createElement("button");
    button.type = "submit";
    button.textContent = "Continue";
    form.append(label, input, button);
    section.append(question, form);
  } else if (result.status === "failed") {
    const error = document.createElement("p");
    error.className = "notice error";
    error.textContent = result.error || "The workflow failed.";
    section.append(error);
  }
  if (result.sql_query) {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "View generated SQL";
    const pre = document.createElement("pre");
    pre.textContent = result.sql_query;
    details.append(summary, pre);
    section.append(details);
  }
  container.replaceChildren(section);
}
