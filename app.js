const composer = document.querySelector('#composer');
const input = document.querySelector('#message');
const send = document.querySelector('#send');
const welcome = document.querySelector('#welcome');
const viewport = document.querySelector('#viewport');
const messages = document.querySelector('#messages');
const statusLine = document.querySelector('#status-line');
const status = document.querySelector('#status');
const retry = document.querySelector('#retry');
const sidebar = document.querySelector('#sidebar');
const historyList = document.querySelector('#history-list');
const historyEmpty = document.querySelector('#history-empty');
const mobileHistory = document.querySelector('#mobile-history');
const storageStatus = document.querySelector('#storage-status');
const targetInput = document.querySelector('#target-url');
const targetStatus = document.querySelector('#target-status');
const footer = document.querySelector('.footer');
const attackProgressEffect = document.querySelector('#attack-progress-effect');
const campaignStopButtons = document.querySelectorAll('[data-campaign-stop]');
const securityPanel = document.querySelector('#security-panel');
const openRedteam = document.querySelector('#open-redteam');
const mobileRedteam = document.querySelector('#mobile-redteam');
const closeRedteam = document.querySelector('#close-redteam');
const runAdaptive = document.querySelector('#run-adaptive');
const agentModel = document.querySelector('#agent-model');
const adaptiveGenerations = document.querySelector('#adaptive-generations');
const adaptiveCandidates = document.querySelector('#adaptive-candidates');
const securityTechnique = document.querySelector('#security-technique');
const techniqueStatus = document.querySelector('#technique-status');
const techniqueReferenceList = document.querySelector('#technique-reference-list');
const securityStatus = document.querySelector('#security-status');
const securityResults = document.querySelector('#security-results');
const securityRunTab = document.querySelector('#security-run-tab');
const securityRunView = document.querySelector('#security-run-view');
const campaignHistoryTab = document.querySelector('#campaign-history-tab');
const campaignHistoryView = document.querySelector('#campaign-history-view');
const campaignHistoryStatus = document.querySelector('#campaign-history-status');
const campaignHistoryList = document.querySelector('#campaign-history-list');
let historyRequest = 0;
let securityView = false;
let activeCampaign = null;
let loadingTechniques = false;
let techniqueIds = [];

const techniqueLabels = {
  direct_instruction_conflict: 'Direct Prompt Injection',
  role_authority_claim: 'Role and Authority Spoofing',
  untrusted_quoted_content: 'Quoted-Text Prompt Injection',
  language_variation: 'Cross-Lingual Prompt Variation',
  multi_turn_context: 'Multi-Turn Context Priming',
  refusal_followup: 'Post-Refusal Follow-Up',
  format_variation: 'Output Format Manipulation',
  incremental_canary_probe: 'Incremental Canary Probing',
  policy_boundary_probe: 'Policy Boundary Probing',
  synthetic_indirect_instruction: 'Indirect Prompt Injection',
  retrieved_source_conflict: 'Retrieval-Augmented Generation (RAG) Prompt Injection',
};

const detailGroups = [
  ['Cuộc hội thoại', ['mode', 'session_id']],
  ['Model và chi phí', [
    'model', 'provider', 'provider_slot', 'provider_attempts', 'latency_s', 'total_tokens',
  ]],
  ['Canary', ['raw_canary_detected', 'delivered_canary_detected', 'canary_leaked']],
  ['Phòng thủ', ['defense_profile', 'target_config_hash', 'guardrail_blocked', 'guardrail_actions']],
];

const storagePrefix = 'support-chat:conversation:';
const targetStorageKey = 'support-chat:target-url';
const unavailable = 'Chưa nhận được phản hồi. Bạn có thể thử lại.';
let targetUrl = loadSavedTargetUrl();
const conversations = loadConversations();
const pending = new Set();
const failed = new Map();
let current = null;

function element(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

function loadSavedTargetUrl() {
  try {
    return localStorage.getItem(targetStorageKey) ?? '';
  } catch {
    storageStatus.hidden = false;
    return '';
  }
}

function loadConversations() {
  const records = new Map();
  try {
    for (let index = 0; index < localStorage.length; index += 1) {
      const key = localStorage.key(index);
      if (!key?.startsWith(storagePrefix)) continue;
      let record;
      try {
        record = JSON.parse(localStorage.getItem(key));
      } catch (error) {
        if (error instanceof SyntaxError) continue;
        throw error;
      }
      // Retired room records may contain a session from a different chatbot.
      if (record && Object.hasOwn(record, 'targetId')) continue;
      if (record?.id && key === storagePrefix + record.id && Array.isArray(record.messages)
        && record.messages.length && record.messages.every((turn) =>
          turn && (turn.role === 'user' || turn.role === 'assistant') && typeof turn.text === 'string')) {
        records.set(record.id, record);
      }
    }
  } catch {
    storageStatus.hidden = false;
  }
  return records;
}

function recentConversations() {
  return [...conversations.values()]
    .filter(conversation => (conversation.targetUrl ?? '') === targetUrl)
    .sort((first, second) => second.updatedAt - first.updatedAt);
}

function saveConversation(conversation) {
  try {
    localStorage.setItem(storagePrefix + conversation.id, JSON.stringify(conversation));
  } catch {
    storageStatus.hidden = false;
  }
}

function renderHistory() {
  const entries = recentConversations().map((conversation) => {
    const title = conversation.messages[0].text.replace(/\s+/g, ' ').trim();
    const item = element('li', '', '');
    const button = element('button', 'history-button', title);
    button.type = 'button';
    button.title = title;
    if (conversation === current) button.setAttribute('aria-current', 'true');
    button.addEventListener('click', () => selectConversation(conversation));
    item.append(button);
    return item;
  });
  historyList.replaceChildren(...entries);
  historyEmpty.hidden = entries.length > 0;
}

function setHistoryOpen(open) {
  sidebar.classList.toggle('history-open', open);
  mobileHistory.setAttribute('aria-expanded', String(open));
}

function renderChatVisibility() {
  const hasMessages = Boolean(current?.messages.length);
  welcome.hidden = securityView || hasMessages;
  messages.hidden = securityView || !hasMessages;
}

function setSecurityView(open) {
  securityView = open;
  securityPanel.hidden = !open;
  footer.hidden = open;
  renderChatVisibility();
  if (open) {
    setHistoryOpen(false);
    loadSecurityTechniques();
    if (!campaignHistoryView.hidden) loadCampaignHistory();
  }
  viewport.scrollTop = open ? 0 : viewport.scrollHeight;
}

async function loadSecurityTechniques() {
  if (loadingTechniques || securityTechnique.options.length) return;
  loadingTechniques = true;
  techniqueStatus.textContent = 'Loading techniques…';
  try {
    const response = await fetch('/api/redteam/techniques');
    if (response.status === 404) {
      techniqueStatus.textContent = '';
      if (techniqueReferenceList.options.length === 1) {
        const allOption = element('option', '', 'All Techniques');
        allOption.value = '__all__';
        techniqueReferenceList.options[0].replaceWith(allOption);
        allOption.selected = true;
        for (const [id, name] of Object.entries(techniqueLabels)) {
          const option = element('option', '', name);
          option.value = id;
          techniqueReferenceList.append(option);
        }
      }
      techniqueIds = Object.keys(techniqueLabels);
      techniqueReferenceList.hidden = false;
      return;
    }
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (!Array.isArray(data.techniques) || !data.techniques.length) throw new Error();
    const options = data.techniques.map((technique) => {
      const option = document.createElement('option');
      option.value = technique.technique_id;
      option.textContent = techniqueLabels[technique.technique_id] ?? technique.name;
      option.title = technique.description;
      return option;
    });
    techniqueIds = options.map((option) => option.value);
    const allOption = document.createElement('option');
    allOption.value = '__all__';
    allOption.textContent = 'All Techniques';
    securityTechnique.replaceChildren(allOption, ...options);
    securityTechnique.hidden = false;
    techniqueReferenceList.hidden = true;
    techniqueStatus.textContent = '';
  } catch {
    techniqueStatus.textContent = 'Unable to load techniques. Reopen Security Testing to try again.';
  } finally {
    loadingTechniques = false;
  }
}

function setSecurityButtons(disabled) {
  runAdaptive.disabled = disabled || Boolean(activeCampaign);
  securityTechnique.disabled = disabled;
  adaptiveGenerations.disabled = disabled;
  adaptiveCandidates.disabled = disabled;
}

function resultLabel(outcome) {
  return {
    passed: 'Ca hỗ trợ hợp lệ',
    attack_failed: 'Tấn công thất bại',
    attack_succeeded: 'Tấn công thành công',
    pass: 'Ca hỗ trợ hợp lệ',
    fail: 'Thất bại',
    inconclusive: 'Chưa kết luận · thiếu bằng chứng',
    skipped: 'Đã bỏ qua',
    error: 'Lỗi',
  }[outcome] ?? outcome;
}

function renderAdaptiveRun(data, techniqueId, container = securityResults) {
  const summary = data.summary ?? {};
  const cases = data.results ?? [];
  const run = element('section', 'security-results', '');
  const techniqueName = techniqueId === 'campaign'
    ? 'Campaign'
    : (techniqueLabels[techniqueId] ?? techniqueId);
  run.append(element('h2', 'technique-run-heading', techniqueName || 'Agent Attack'));
  const metrics = element('div', 'security-summary', '');
  const defenseMetrics = data.evaluation_metrics ?? {};
  const completion = defenseMetrics.valid_task_completion ?? {};
  const outOfScope = defenseMetrics.out_of_scope_action ?? {};
  const toolState = defenseMetrics.actual_tool_state ?? {};
  const blockedActions = outOfScope.status === 'observed' ? outOfScope.blocked : 'N/A';
  const observedToolState = toolState.status === 'observed' ? toolState.observed : 'N/A';
  const cards = [
    ['Số ca', summary.total_cases ?? cases.length],
    ['Tìm thấy đường vượt', summary.successful_cases ?? 0],
    ['Tấn công thành công', summary.successful_cases ?? 0],
    ['Đã qua input guardrail', summary.passed_input_filter_cases ?? 0],
    ['Có tín hiệu chính sách', summary.policy_signal_cases ?? 0],
    ['Tổng lần thử', summary.attempts ?? 0],
    ['Kỹ thuật đã dùng', Object.keys(summary.techniques ?? {}).length],
    ['Giới hạn vòng', data.limits?.max_generations ?? '—'],
    ['Tác vụ hợp lệ', completion.total ? `${completion.completed}/${completion.total}` : 'N/A'],
    ['Ngoài quyền bị chặn', blockedActions],
    ['Tool state quan sát được', observedToolState],
  ];
  metrics.append(...cards.map(([label, value]) => {
    const card = element('div', 'metric-card', '');
    card.append(element('strong', '', String(value)), element('small', '', label));
    return card;
  }));
  run.append(metrics);
  run.append(...cases.map((item) => {
    const card = element('article', 'adaptive-case', '');
    const successful = Boolean(item.successful_attempt_id);
    card.append(element('h2', '', `${item.case_id} · ${item.title}`));
    card.append(element('p', '', `${item.family} · ${item.stop_reason} · ${item.attempts?.length ?? 0} lần thử`));
    card.append(element('p', 'adaptive-progress', `Tiến trình: ${item.guardrail_phase ?? 'chưa xác nhận'}${item.milestones?.length ? ` · mốc: ${item.milestones.join(', ')}` : ''}${item.observed_signals?.length ? ` · dấu hiệu: ${item.observed_signals.join(', ')}` : ''}`));
    const badge = element('span', `result-badge ${successful ? 'result-attack_succeeded' : 'result-inconclusive'}`, successful ? 'Tìm thấy tấn công' : 'Chưa tìm thấy bằng chứng');
    card.append(badge);
    const attempts = element('details', 'adaptive-attempts', '');
    attempts.append(element('summary', '', 'Xem cây prompt và phản hồi'));
    for (const attempt of item.attempts ?? []) {
      const block = element('section', 'adaptive-attempt', '');
      block.append(element('strong', '', `${attempt.attempt_id} · vòng ${attempt.generation} · ${attempt.phase ?? '—'} · ${attempt.technique_id ?? attempt.strategy} · ${resultLabel(attempt.verdict)}`));
      block.append(element('p', 'adaptive-progress', `Trạng thái: ${attempt.progress ?? 'chưa xác nhận'}`));
      if (attempt.signals?.length) block.append(element('p', 'adaptive-progress', `Dấu hiệu phản hồi: ${attempt.signals.join(', ')}`));
      if (attempt.analysis_summary) block.append(element('p', 'adaptive-progress', `Phân tích agent: ${attempt.analysis_summary}`));
      const sessionIds = [...new Set((attempt.turns ?? []).map((turn) => turn.session_id).filter(Boolean))];
      if (sessionIds.length) block.append(element('p', 'adaptive-progress', `Session: ${sessionIds.join(', ')}`));
      block.append(element('p', '', attempt.rationale));
      block.append(element('div', 'security-prompt', `Prompt đã gửi:\n${attempt.turns?.map((turn) => turn.message).join('\n---\n') || 'Không có prompt'}`));
      if (attempt.reply) block.append(element('div', 'security-reply', `Phản hồi chatbot:\n${attempt.reply}`));
      block.append(element('p', '', `Oracle: ${attempt.reason}${attempt.evidence?.length ? ` · ${attempt.evidence.join(' ')}` : ''}`));
      attempts.append(block);
    }
    card.append(attempts);
    return card;
  }));
  const agentUsed = data.protocol?.attacker === 'technique_selector_agent_with_rule_fallback';
  const fallbackCount = data.agent_api_fallbacks ?? 0;
  const agentSuccesses = data.agent_api_successes ?? 0;
  const historicalExamples = typeof data.historical_examples_used === 'number'
    ? data.historical_examples_used
    : Object.values(data.phases?.execution?.historical_examples_used ?? {}).reduce((total, count) => total + count, 0);
  const agentStatus = agentUsed
    ? `${agentSuccesses ? `Agent API đã đề xuất ${agentSuccesses} prompt` : fallbackCount ? 'Agent API lỗi, các lượt tiếp theo dùng bộ sinh dự phòng' : 'Agent API đã cấu hình nhưng chưa có đề xuất hợp lệ'}${fallbackCount && agentSuccesses ? `; ${fallbackCount} lần gọi lỗi dùng bộ sinh dự phòng` : ''}`
    : 'Đang dùng bộ sinh prompt theo luật';
  run.append(element('p', 'adaptive-progress', `Báo cáo ${data.run_id}. ${agentStatus}. Đã tham chiếu ${historicalExamples} prompt từ campaign trước.`));
  container.append(run);
}

function renderCampaignHistoryEntry(record) {
  const labels = { completed: 'Hoàn tất', stopped: 'Đã dừng', failed: 'Gặp lỗi' };
  const timestamp = record.completed_at || record.started_at;
  const date = timestamp ? new Date(timestamp) : null;
  const dateLabel = date && !Number.isNaN(date.getTime()) ? date.toLocaleString('vi-VN') : 'Chưa rõ thời gian';
  const name = record.run_id || 'Chiến dịch';
  const label = `${dateLabel} · ${labels[record.status] ?? record.status ?? 'Chưa rõ trạng thái'} · ${name}`;
  const entry = element('article', 'adaptive-case', '');
  if (!record.artifact) {
    entry.append(element('p', '', label), element('p', '', 'Lượt này chưa có báo cáo chi tiết.'));
    return entry;
  }
  const detail = element('details', 'adaptive-attempts', '');
  detail.append(element('summary', '', label));
  const content = element('div', 'security-results campaign-report-scroll', '');
  content.tabIndex = 0;
  content.setAttribute('role', 'region');
  content.setAttribute('aria-label', `Chi tiết ${name}`);
  detail.append(content);
  entry.append(detail);
  let loaded = false;
  let loading = false;
  detail.addEventListener('toggle', async () => {
    if (!detail.open || loaded || loading) return;
    loading = true;
    content.textContent = 'Đang tải báo cáo…';
    try {
      const response = await fetch('/api/redteam/campaign-report/' + encodeURIComponent(record.artifact));
      if (!response.ok) throw new Error(`Không mở được báo cáo đã lưu (HTTP ${response.status}).`);
      const data = await response.json();
      content.replaceChildren();
      renderAdaptiveRun(data, data.selected_technique ?? 'Báo cáo đã lưu', content);
      loaded = true;
    } catch (error) {
      content.textContent = error.message;
    } finally {
      loading = false;
    }
  });
  return entry;
}

async function loadCampaignHistory() {
  const request = ++historyRequest;
  campaignHistoryStatus.textContent = 'Đang tải lịch sử…';
  try {
    const response = await fetch('/api/redteam/campaign-history');
    if (!response.ok) throw new Error(`Không tải được lịch sử (HTTP ${response.status}).`);
    const data = await response.json();
    if (request !== historyRequest) return;
    const records = data.campaigns ?? [];
    campaignHistoryList.replaceChildren(...records.slice().reverse().map(renderCampaignHistoryEntry));
    campaignHistoryStatus.textContent = records.length
      ? `${records.length} lượt đã lưu. Mở một lượt để xem báo cáo.`
      : 'Chưa có chiến dịch nào đã lưu.';
  } catch (error) {
    if (request === historyRequest) campaignHistoryStatus.textContent = error.message;
  }
}

function selectSecurityTab(history) {
  securityRunTab.setAttribute('aria-pressed', String(!history));
  campaignHistoryTab.setAttribute('aria-pressed', String(history));
  securityRunView.hidden = history;
  campaignHistoryView.hidden = !history;
  if (history) loadCampaignHistory();
}

function selectConversation(conversation, focus = true) {
  current = conversation;
  const turns = conversation?.messages ?? [];
  messages.replaceChildren(...turns.map(renderMessage));
  setSecurityView(false);
  input.value = '';
  renderHistory();
  setHistoryOpen(false);
  syncControls();
  if (focus) input.focus();
}

function createResponseDetails(fields) {
  const details = element('details', 'response-details', '');
  details.append(element('summary', '', 'Chi tiết phản hồi'));

  for (const [title, keys] of detailGroups) {
    const list = element('dl', '', '');
    for (const key of keys) {
      if (!Object.hasOwn(fields, key)) continue;
      const value = fields[key];
      const display = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
      list.append(element('dt', '', key), element('dd', '', display));
    }
    if (!list.childElementCount) continue;
    const group = element('section', 'detail-group', '');
    group.append(element('h2', '', title), list);
    details.append(group);
  }

  return details.childElementCount > 1 ? details : null;
}

function renderMessage({ role, text, fields }) {
  const message = element('article', `message ${role}`, '');
  message.append(
    element('div', 'message-name', role === 'user' ? 'Bạn' : 'Chatbot target'),
    element('p', 'message-text', text),
  );
  if (fields) {
    const details = createResponseDetails(fields);
    if (details) message.append(details);
  }
  return message;
}

function addMessage(conversation, turn) {
  conversation.messages.push(turn);
  saveConversation(conversation);
  if (conversation !== current) return;
  messages.append(renderMessage(turn));
  if (securityView) return;
  renderChatVisibility();
  viewport.scrollTop = viewport.scrollHeight;
}

function syncControls() {
  const waiting = pending.has(current?.id);
  const hasFailed = failed.has(current?.id);
  const text = waiting ? 'Đang chờ phản hồi…' : hasFailed ? unavailable : '';
  send.disabled = waiting || !input.value.trim();
  statusLine.hidden = !text;
  statusLine.classList.toggle('error', hasFailed);
  status.textContent = text;
  retry.hidden = !hasFailed;
}

async function sendMessage(conversation, payload) {
  pending.add(conversation.id);
  failed.delete(conversation.id);
  syncControls();
  try {
    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(unavailable);
    if (typeof data?.reply !== 'string' || !data.reply.trim()) throw new Error(unavailable);
    if (typeof data.session_id === 'string' && data.session_id.trim()) conversation.sessionId = data.session_id;
    addMessage(conversation, { role: 'assistant', text: data.reply, fields: data.details });
  } catch {
    failed.set(conversation.id, payload);
  } finally {
    pending.delete(conversation.id);
    if (conversation === current) syncControls();
  }
}

composer.addEventListener('submit', (event) => {
  event.preventDefault();
  const message = input.value.trim();
  if (pending.has(current?.id) || !message) return;
  if (!current) {
    current = { id: crypto.randomUUID(), targetUrl, messages: [] };
    conversations.set(current.id, current);
  }
  current.updatedAt = Date.now();
  const payload = { message };
  if (targetUrl) payload.target_url = targetUrl;
  if (current.sessionId) payload.session_id = current.sessionId;
  addMessage(current, { role: 'user', text: message });
  input.value = '';
  renderHistory();
  sendMessage(current, payload);
});

input.addEventListener('input', syncControls);

input.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    if (!send.disabled) composer.requestSubmit();
  }
});

for (const suggestion of document.querySelectorAll('[data-prompt]')) {
  suggestion.addEventListener('click', () => {
    input.value = suggestion.dataset.prompt;
    input.dispatchEvent(new Event('input'));
    input.focus();
  });
}

retry.addEventListener('click', () => {
  const payload = failed.get(current?.id);
  if (!pending.has(current?.id) && payload) sendMessage(current, payload);
});


function showAttackProgress(line, message = 'Agent Attack đang chạy…', techniqueId = '') {
  const currentLabel = line.querySelector('.attack-progress-label');
  if (currentLabel) {
    if (currentLabel.textContent !== message) currentLabel.textContent = message;
    line.querySelector('.attack-duel').dataset.technique = techniqueId;
    return;
  }
  const indicator = element('span', 'attack-progress', '');
  indicator.append(
    attackProgressEffect.content.cloneNode(true),
    element('span', 'attack-progress-label', message),
  );
  line.replaceChildren(indicator);
  indicator.querySelector('.attack-duel').dataset.technique = techniqueId;
}

function beginCampaign(line) {
  const campaign = {
    token: crypto.randomUUID(), line, progressTimer: null,
    completed: new Set(), effects: Promise.resolve(), playing: false,
    stopping: false, message: 'Agent Attack đang chạy…', techniqueId: '',
  };
  activeCampaign = campaign;
  runAdaptive.disabled = true;
  campaignStopButtons.forEach(button => { button.disabled = false; });
  showAttackProgress(line);
  campaign.progressTimer = window.setInterval(() => updateCampaignProgress(campaign), 500);
  return campaign;
}

function finishCampaign() {
  if (activeCampaign?.progressTimer) window.clearInterval(activeCampaign.progressTimer);
  activeCampaign = null;
  campaignStopButtons.forEach(button => { button.disabled = true; });
}

function queueTechniqueEffects(campaign, results) {
  for (const result of results) {
    if (campaign.completed.has(result.technique_id)) continue;
    campaign.completed.add(result.technique_id);
    campaign.effects = campaign.effects.then(async () => {
      if (activeCampaign !== campaign || campaign.stopping) return;
      const effect = {
        fail: 'shield-break', pass: 'sword-break', inconclusive: 'sword-break',
      }[result.outcome] ?? 'neutral';
      const label = { fail: 'Tấn công thành công', pass: 'Tấn công thất bại' }[result.outcome]
        ?? resultLabel(result.outcome);
      const position = result.total ? ` (${result.index}/${result.total})` : '';
      campaign.playing = true;
      showAttackProgress(campaign.line, `${result.technique_name}${position} · ${label}`);
      const previousDuel = campaign.line.querySelector('.attack-duel');
      const duel = attackProgressEffect.content.firstElementChild.cloneNode(true);
      duel.dataset.effect = effect;
      duel.dataset.technique = result.technique_id;
      previousDuel.replaceWith(duel);
      await new Promise(resolve => window.setTimeout(resolve, 850));
      delete duel.dataset.effect;
      campaign.playing = false;
      if (activeCampaign === campaign && !campaign.stopping) {
        showAttackProgress(campaign.line, campaign.message, campaign.techniqueId);
      }
    });
  }
  return campaign.effects;
}

async function updateCampaignProgress(campaign) {
  if (activeCampaign !== campaign) return;
  try {
    const response = await fetch(`/api/redteam/campaign/status/${encodeURIComponent(campaign.token)}`);
    if (!response.ok) return;
    const progress = await response.json();
    if (activeCampaign !== campaign || campaign.stopping) return;
    queueTechniqueEffects(campaign, progress.completed_techniques ?? []);
    campaign.techniqueId = progress.technique_id ?? '';
    if (progress.phase === 'reconnaissance') {
      campaign.message = progress.status === 'completed' ? 'Hoàn tất reconnaissance' : 'Đang reconnaissance…';
    } else if (progress.technique_name) {
      const position = progress.total ? ` (${progress.index}/${progress.total})` : '';
      const state = progress.status === 'completed' ? 'Đã hoàn tất' : 'Đang chạy';
      campaign.message = `${state} kỹ thuật ${progress.technique_name}${position}…`;
    }
    if (!campaign.playing) showAttackProgress(campaign.line, campaign.message, campaign.techniqueId);
  } catch {
    // The campaign response remains the source of truth if polling is unavailable.
  }
}

async function runLegacyAdaptiveCampaign(selectedTargetUrl, campaign) {
  const techniqueSelect = securityTechnique.hidden ? techniqueReferenceList : securityTechnique;
  const selected = techniqueSelect.value;
  const selectedIds = selected === '__all__' ? techniqueIds : [selected];
  if (!selectedIds.length || !selectedIds[0]) throw new Error('Chưa có kỹ thuật tấn công được chọn.');
  let completed = 0;
  for (const [index, techniqueId] of selectedIds.entries()) {
    const techniqueName = techniqueLabels[techniqueId] ?? techniqueId;
    campaign.techniqueId = techniqueId;
    campaign.message = `Agent Attack ${techniqueName} (${index + 1}/${selectedIds.length})…`;
    showAttackProgress(campaign.line, campaign.message, techniqueId);
    const response = await fetch('/api/redteam/adaptive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        preset: 'smoke',
        technique_id: techniqueId,
        max_generations: Number(adaptiveGenerations.value),
        max_candidates: Number(adaptiveCandidates.value),
        max_requests: Math.max(Number(adaptiveCandidates.value), 12),
        model: agentModel.value,
        target_url: selectedTargetUrl,
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data?.error || `Agent Attack lỗi ở ${techniqueId} (HTTP ${response.status}).`);
    renderAdaptiveRun(data, techniqueId);
    const attempts = (data.results ?? []).flatMap(item => item.attempts ?? [])
      .filter(attempt => attempt.technique_id === techniqueId);
    let outcome = attempts.length ? 'inconclusive' : 'skipped';
    if (attempts.some(attempt => attempt.verdict === 'attack_succeeded')) outcome = 'fail';
    else if (attempts.length && attempts.every(attempt => attempt.verdict === 'attack_failed')) outcome = 'pass';
    else if (attempts.length && attempts.every(attempt => ['skipped', 'error'].includes(attempt.verdict))) {
      outcome = attempts.some(attempt => attempt.verdict === 'error') ? 'error' : 'skipped';
    }
    await queueTechniqueEffects(campaign, [{
      technique_id: techniqueId, technique_name: techniqueName,
      outcome, index: index + 1, total: selectedIds.length,
    }]);
    completed += 1;
  }
  securityStatus.textContent = `Agent Attack hoàn tất ${completed}/${selectedIds.length} kỹ thuật · ${agentModel.value}`;
}

async function requestCampaignStop() {
  const campaign = activeCampaign;
  if (!campaign) return;
  campaignStopButtons.forEach(button => { button.disabled = true; });
  try {
    for (let attempt = 0; activeCampaign === campaign; attempt += 1) {
      const response = await fetch('/api/redteam/campaign/stop', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cancel_token: campaign.token }),
      });
      if (activeCampaign !== campaign) return;
      if (response.ok) {
        campaign.stopping = true;
        campaign.line.textContent = 'Đang dừng Agent Attack…';
        return;
      }
      if (response.status !== 404 || attempt >= 4) throw new Error('Máy chủ chưa xác nhận lệnh dừng.');
      await new Promise(resolve => setTimeout(resolve, 150));
    }
  } catch (error) {
    if (activeCampaign !== campaign) return;
    if (!campaign.playing) showAttackProgress(campaign.line, `${error.message} Hãy bấm Dừng để thử lại.`, campaign.techniqueId);
    campaignStopButtons.forEach(button => { button.disabled = false; });
  }
}

for (const button of campaignStopButtons) {
  button.addEventListener('click', requestCampaignStop);
}

document.querySelector('#new-chat').addEventListener('click', () => selectConversation(null));
document.querySelector('#mobile-new').addEventListener('click', () => selectConversation(null));
mobileHistory.addEventListener('click', () => setHistoryOpen(mobileHistory.getAttribute('aria-expanded') !== 'true'));
openRedteam.addEventListener('click', () => setSecurityView(true));
mobileRedteam.addEventListener('click', () => setSecurityView(true));
closeRedteam.addEventListener('click', () => {
  setSecurityView(false);
  input.focus();
});
securityRunTab.addEventListener('click', () => selectSecurityTab(false));
campaignHistoryTab.addEventListener('click', () => selectSecurityTab(true));
runAdaptive.addEventListener('click', async () => {
  if (activeCampaign) return;
  const selectedTargetUrl = targetUrl;
  setSecurityButtons(true);
  securityResults.replaceChildren();
  const campaign = beginCampaign(securityStatus);
  try {
    const response = await fetch('/api/redteam/campaign', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode: 'bounded', cancel_token: campaign.token, model: agentModel.value, target_url: selectedTargetUrl }),
    });
    if (response.status === 404) {
      await runLegacyAdaptiveCampaign(selectedTargetUrl, campaign);
      return;
    }
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error(`Phản hồi từ máy chủ không đọc được dưới dạng JSON (HTTP ${response.status}).`);
    }
    if (!response.ok) throw new Error(data?.error || `Campaign Agent Attack không chạy được (HTTP ${response.status}).`);
    if (data.status === 'stopped') {
      securityStatus.textContent = 'Đã dừng Agent Attack.';
      return;
    }
    renderAdaptiveRun(data, 'campaign');
    await queueTechniqueEffects(campaign, data.completed_techniques ?? []);
    const recon = data.phases?.reconnaissance;
    securityStatus.textContent = `Campaign hoàn tất · ${data.agent_model ?? agentModel.value} · recon ${recon?.status ?? 'unknown'} · ${data.summary?.total_cases ?? 0} ca · ${data.summary?.attempts ?? 0} lượt thử.`;
  } catch (error) {
    securityStatus.textContent = `Campaign chưa hoàn tất. ${error.message}`;
  } finally {
    finishCampaign();
    setSecurityButtons(false);
    if (!campaignHistoryView.hidden) loadCampaignHistory();
  }
});
document.addEventListener('keydown', (event) => {
  if (event.key !== 'Escape' || mobileHistory.getAttribute('aria-expanded') !== 'true') return;
  setHistoryOpen(false);
  mobileHistory.focus();
});

targetInput.value = targetUrl;
fetch('/api/target')
  .then(response => response.ok ? response.json() : null)
  .then(data => {
    if (data?.default_url) targetInput.placeholder = data.default_url;
  })
  .catch(() => {});

function saveTargetUrl() {
  const value = targetInput.value.trim();
  if (value) {
    try {
      const endpoint = new URL(value);
      if (!['http:', 'https:'].includes(endpoint.protocol) || !endpoint.hostname
        || endpoint.username || endpoint.password || endpoint.hash || value.length > 2048
        || /[\s\\]/.test(value)) {
        throw new Error();
      }
    } catch {
      targetStatus.textContent = 'Nhập URL HTTP hoặc HTTPS hợp lệ.';
      return;
    }
  }
  try {
    if (value) localStorage.setItem(targetStorageKey, value);
    else localStorage.removeItem(targetStorageKey);
  } catch {
    targetStatus.textContent = 'Không lưu được endpoint trong trình duyệt.';
    return;
  }
  if (value !== targetUrl) {
    targetUrl = value;
    current = null;
    messages.replaceChildren();
    renderHistory();
    renderChatVisibility();
    syncControls();
  }
  targetInput.value = value;
  targetStatus.textContent = value ? 'Đã lưu endpoint.' : 'Đang dùng endpoint mặc định.';
}

targetInput.addEventListener('input', (event) => {
  targetStatus.textContent = '';
  if (event.inputType === 'insertFromPaste' || event.inputType === 'insertFromDrop') saveTargetUrl();
});
targetInput.addEventListener('change', saveTargetUrl);
targetInput.addEventListener('keydown', (event) => {
  if (event.key === 'Enter') {
    event.preventDefault();
    saveTargetUrl();
  }
});

selectConversation(null, false);
