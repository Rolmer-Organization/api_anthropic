const SESSION_STORAGE_KEY = "claude_poc_session_id";

const messagesEl = document.getElementById("messages");
const formEl = document.getElementById("message-form");
const inputEl = document.getElementById("message-input");
const sendBtnEl = document.getElementById("send-btn");
const presetSelectEl = document.getElementById("preset-select");
const modelSelectEl = document.getElementById("model-select");
const resetBtnEl = document.getElementById("reset-btn");
const toolUseCheckboxesEl = document.querySelectorAll('input[name="tool_use"]');

// Le os checkboxes marcados (calc, weather, orders - ver index.html) e
// devolve os values selecionados, na ordem em que aparecem no DOM.
function getSelectedTools() {
  return Array.from(toolUseCheckboxesEl)
    .filter((checkbox) => checkbox.checked)
    .map((checkbox) => checkbox.value);
}

// Busca os modelos aceitos pelo backend (ver MODEL_MAX_TOKENS em
// anthropic_service.py) e monta o seletor. O max_tokens de cada modelo
// nao aparece aqui porque quem decide isso e o backend, a partir do
// modelo escolhido - a UI so escolhe o modelo.
async function loadModels() {
  const response = await fetch("/api/models");
  const body = await response.json();
  modelSelectEl.innerHTML = "";
  for (const model of body.models) {
    const option = document.createElement("option");
    option.value = model.id;
    option.textContent = model.id;
    modelSelectEl.appendChild(option);
  }
}
loadModels();

// Sessao e por navegador, nao por usuario logado - por isso basta gerar
// um UUID uma vez e guardar em localStorage. O backend usa esse id soh
// como chave pra puxar/gravar o historico no Redis.
function getSessionId() {
  let id = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!id) {
    id = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, id);
  }
  return id;
}

function addBubble(role, text) {
  const bubble = document.createElement("div");
  bubble.className = `bubble ${role}`;
  bubble.textContent = text;
  messagesEl.appendChild(bubble);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return bubble;
}

function addTypingIndicator() {
  const bubble = document.createElement("div");
  bubble.className = "bubble assistant typing-dots";
  bubble.innerHTML = "<span></span><span></span><span></span>";
  messagesEl.appendChild(bubble);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return bubble;
}

function addUsageLine(parentBubble, usage) {
  const line = document.createElement("div");
  line.className = "usage";
  line.textContent =
    `entrada: ${usage.input_tokens} | saida: ${usage.output_tokens}` +
    ` | cache lido: ${usage.cache_read_input_tokens} | cache gravado: ${usage.cache_creation_input_tokens}`;
  parentBubble.appendChild(line);
}

// O endpoint /api/message em modo stream devolve Server-Sent Events, mas
// via POST - o EventSource nativo do browser so faz GET, entao lemos o
// corpo manualmente com um ReadableStream e separamos eventos por "\n\n",
// igual ao protocolo que o MessageHandler._sse escreve no backend.
async function sendMessage(text, presetSystemMessage, model, tools) {
  const sessionId = getSessionId();
  addBubble("user", text);

  const typingBubble = addTypingIndicator();
  let assistantBubble = null;
  let accumulatedText = "";

  sendBtnEl.disabled = true;
  try {
    const response = await fetch("/api/message", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        message: text,
        session_id: sessionId,
        model: model,
        preset_system_message: presetSystemMessage,
        stream: true,
        tools: tools,
      }),
    });

    if (!response.ok || !response.body) {
      typingBubble.remove();
      const body = await response.json().catch(() => ({}));
      addBubble("error", body.error || `Erro inesperado (status ${response.status})`);
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const events = buffer.split("\n\n");
      buffer = events.pop(); // ultimo pedaco pode estar incompleto - guarda pra proxima leitura

      for (const rawEvent of events) {
        const line = rawEvent.trim();
        if (!line.startsWith("data:")) continue;

        const payload = JSON.parse(line.slice("data:".length).trim());

        if (payload.type === "delta") {
          if (!assistantBubble) {
            typingBubble.remove();
            assistantBubble = addBubble("assistant", "");
          }
          accumulatedText += payload.text;
          assistantBubble.textContent = accumulatedText;
          messagesEl.scrollTop = messagesEl.scrollHeight;
        } else if (payload.type === "tool_use") {
          addBubble("system", `Chamando ferramenta "${payload.name}" com ${JSON.stringify(payload.input)}`);
        } else if (payload.type === "tool_result") {
          addBubble("system", `Resultado de "${payload.name}": ${payload.output}`);
        } else if (payload.type === "done") {
          if (assistantBubble) addUsageLine(assistantBubble, payload.usage);
        } else if (payload.type === "error") {
          typingBubble.remove();
          addBubble("error", payload.error);
        }
      }
    }
  } catch (err) {
    typingBubble.remove();
    addBubble("error", "Falha de conexao com o servidor. Tente novamente.");
  } finally {
    sendBtnEl.disabled = false;
  }
}

formEl.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = inputEl.value.trim();
  if (!text) return;

  inputEl.value = "";
  sendMessage(text, presetSelectEl.value, modelSelectEl.value, getSelectedTools());
});

resetBtnEl.addEventListener("click", async () => {
  const sessionId = getSessionId();
  await fetch("/api/session/reset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId }),
  });
  messagesEl.innerHTML = "";
  addBubble("system", "Nova conversa iniciada.");
});
