// State management
let tabCounter = 1;
let activeTabId = 0;
let settings = {
    endpoint: 'https://api.openai.com/v1',
    token: '',
    model: 'gpt-4',
    e2bKey: '',
    serperKey: '',
    models: {
        agent: '',
        code: '',
        research: '',
        chat: ''
    }
};

// Track action widgets for result updates (maps tabId -> widget element)
const actionWidgets = {};

// Track notebook counters for each type
let notebookCounters = {
    'agent': 0,
    'code': 0,
    'research': 0,
    'chat': 0
};

const notebookTitles = {
    'command-center': 'COMMAND',
    'agent': 'AGENT',
    'code': 'CODE',
    'research': 'RESEARCH',
    'chat': 'CHAT'
};

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    loadSettings();
    applyTheme(settings.themeColor || 'forest');
    initializeEventListeners();
});

function initializeEventListeners() {
    // Launcher buttons in command center
    document.querySelectorAll('.launcher-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            e.stopPropagation();
            const type = btn.dataset.type;
            createNotebookTab(type);
        });
    });

    // Command center chat functionality
    const commandInput = document.getElementById('input-command');
    const sendCommand = document.getElementById('sendCommand');
    if (commandInput && sendCommand) {
        sendCommand.addEventListener('click', () => sendMessage(0));
        commandInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage(0);
        });
    }

    // New tab button - toggle menu
    const newTabBtn = document.getElementById('newTabBtn');
    const newTabMenu = document.getElementById('newTabMenu');

    if (newTabBtn && newTabMenu) {
        newTabBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            e.preventDefault();

            // Position the menu below the button
            const rect = newTabBtn.getBoundingClientRect();
            newTabMenu.style.top = `${rect.bottom}px`;
            newTabMenu.style.left = `${rect.left}px`;

            newTabMenu.classList.toggle('active');
        });
    }

    // Close menu when clicking outside
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.new-tab-wrapper')) {
            newTabMenu.classList.remove('active');
        }
    });

    // Menu items
    document.querySelectorAll('.menu-item').forEach(item => {
        item.addEventListener('click', () => {
            const type = item.dataset.type;
            createNotebookTab(type);
            newTabMenu.classList.remove('active');
        });
    });

    // Tab switching
    document.addEventListener('click', (e) => {
        const tab = e.target.closest('.tab');
        if (tab && !e.target.closest('.new-tab-wrapper')) {
            if (e.target.classList.contains('tab-close')) {
                closeTab(parseInt(tab.dataset.tabId));
            } else {
                switchToTab(parseInt(tab.dataset.tabId));
            }
        }
    });

    // Settings button
    const settingsBtn = document.getElementById('settingsBtn');
    if (settingsBtn) {
        settingsBtn.addEventListener('click', () => {
            openSettings();
        });
    }

    // Save settings button
    const saveSettingsBtn = document.getElementById('saveSettingsBtn');
    if (saveSettingsBtn) {
        saveSettingsBtn.addEventListener('click', () => {
            saveSettings();
        });
    }

    // Cancel settings button
    const cancelSettingsBtn = document.getElementById('cancelSettingsBtn');
    if (cancelSettingsBtn) {
        cancelSettingsBtn.addEventListener('click', () => {
            switchToTab(0); // Go back to command center
        });
    }

    // Theme color picker
    const themePicker = document.getElementById('theme-color-picker');
    if (themePicker) {
        themePicker.addEventListener('click', (e) => {
            const themeOption = e.target.closest('.theme-option');
            if (themeOption) {
                // Remove selected from all
                themePicker.querySelectorAll('.theme-option').forEach(opt => {
                    opt.classList.remove('selected');
                });
                // Add selected to clicked
                themeOption.classList.add('selected');
                // Update hidden input
                const themeValue = themeOption.dataset.theme;
                document.getElementById('setting-theme-color').value = themeValue;
            }
        });
    }
}

function createNotebookTab(type, initialMessage = null, autoSwitch = true) {
    const tabId = tabCounter++;

    // Increment counter for this notebook type and create enumerated title
    let title;
    if (type !== 'command-center') {
        notebookCounters[type]++;
        title = `${notebookTitles[type]}-${notebookCounters[type]}`;
    } else {
        title = notebookTitles[type];
    }

    // Create tab
    const tab = document.createElement('div');
    tab.className = 'tab';
    tab.dataset.tabId = tabId;
    tab.innerHTML = `
        <span class="tab-title">${title}</span>
        <span class="tab-status" style="display: none;"></span>
        <span class="tab-close">×</span>
    `;

    // Insert into the dynamic tabs container
    const dynamicTabs = document.getElementById('dynamicTabs');
    dynamicTabs.appendChild(tab);

    // Create content
    const content = document.createElement('div');
    content.className = 'tab-content';
    content.dataset.contentId = tabId;
    content.innerHTML = createNotebookContent(type, tabId);

    document.querySelector('.content-area').appendChild(content);

    // Only switch to new tab if autoSwitch is true
    if (autoSwitch) {
        switchToTab(tabId);
    }

    // Add event listeners for the new content
    if (type !== 'command-center') {
        const input = content.querySelector('input');
        const sendBtn = content.querySelector('.input-container button');

        if (input && sendBtn) {
            sendBtn.addEventListener('click', () => sendMessage(tabId));
            input.addEventListener('keypress', (e) => {
                if (e.key === 'Enter') sendMessage(tabId);
            });
        }

        // If this is a code notebook, start the sandbox proactively
        if (type === 'code') {
            startSandbox(tabId);
        }

        // If there's an initial message, automatically send it
        if (initialMessage && input) {
            input.value = initialMessage;
            // Small delay to ensure everything is set up
            setTimeout(() => {
                sendMessage(tabId);
            }, 100);
        }
    }

    return tabId; // Return the tabId so we can reference it
}

function createNotebookContent(type, tabId) {
    if (type === 'command-center') {
        return document.querySelector('[data-content-id="0"]').innerHTML;
    }

    const placeholders = {
        'agent': 'Enter task for agent...',
        'code': 'Enter code query...',
        'research': 'Enter research topic...',
        'chat': 'Enter message...'
    };

    const fullTitles = {
        'agent': 'AGENT',
        'code': 'CODE',
        'research': 'RESEARCH',
        'chat': 'CHAT'
    };

    // Use unique ID combining type and tabId to ensure unique container IDs
    const uniqueId = `${type}-${tabId}`;

    return `
        <div class="notebook-interface">
            <div class="notebook-header">
                <div>
                    <div class="notebook-type">${type.replace('-', ' ').toUpperCase()}</div>
                    <h2>${fullTitles[type]}</h2>
                </div>
            </div>
            <div class="notebook-body">
                <div class="chat-container" id="messages-${uniqueId}" data-notebook-type="${type}">
                </div>
            </div>
            <div class="input-area">
                <div class="input-container">
                    <input type="text" placeholder="${placeholders[type]}" id="input-${uniqueId}">
                    <button>SEND</button>
                </div>
            </div>
        </div>
    `;
}

function switchToTab(tabId) {
    // Deactivate all tabs
    document.querySelectorAll('.tab').forEach(tab => {
        tab.classList.remove('active');
    });
    document.querySelectorAll('.tab-content').forEach(content => {
        content.classList.remove('active');
    });

    // Activate selected tab
    const tab = document.querySelector(`[data-tab-id="${tabId}"]`);
    const content = document.querySelector(`[data-content-id="${tabId}"]`);

    if (content) {
        // For settings, there's no tab, just show the content
        if (tabId === 'settings') {
            content.classList.add('active');
            activeTabId = tabId;
        } else if (tab) {
            tab.classList.add('active');
            content.classList.add('active');
            activeTabId = tabId;
        }
    }
}

function closeTab(tabId) {
    if (tabId === 0) return; // Can't close command center

    const tab = document.querySelector(`[data-tab-id="${tabId}"]`);
    const content = document.querySelector(`[data-content-id="${tabId}"]`);

    if (tab && content) {
        // Check if this is a code notebook and stop its sandbox
        const chatContainer = content.querySelector('.chat-container');
        if (chatContainer && chatContainer.dataset.notebookType === 'code') {
            stopSandbox(tabId);
        }

        tab.remove();
        content.remove();

        // Switch to command center if closing active tab
        if (activeTabId === tabId) {
            switchToTab(0);
        }
    }
}

async function sendMessage(tabId) {
    const content = document.querySelector(`[data-content-id="${tabId}"]`);
    if (!content) return;

    const input = content.querySelector('input[type="text"]');
    const chatContainer = content.querySelector('.chat-container');

    if (!input || !chatContainer) return;

    const message = input.value.trim();
    if (!message) return;

    // Remove welcome message if it exists (only on first user message)
    const welcomeMsg = chatContainer.querySelector('.welcome-message');
    const isFirstMessage = welcomeMsg !== null;
    if (welcomeMsg) {
        welcomeMsg.remove();
    }

    // Add user message
    const userMsg = document.createElement('div');
    userMsg.className = 'message user';
    userMsg.innerHTML = `
        <div class="message-label">USER</div>
        <div class="message-content">${escapeHtml(message)}</div>
    `;
    chatContainer.appendChild(userMsg);

    // Generate a title for the notebook if this is the first message and not command center
    if (isFirstMessage && tabId !== 0) {
        generateNotebookTitle(tabId, message);
    }

    // Clear input and disable it during processing
    input.value = '';
    input.disabled = true;

    // Set tab to generating state
    setTabGenerating(tabId, true);

    // Determine notebook type from chat container ID
    const notebookType = getNotebookTypeFromContainer(chatContainer);

    // Get conversation history (including the just-added user message)
    const messages = getConversationHistory(chatContainer);

    // Stream response from backend
    await streamChatResponse(messages, chatContainer, notebookType, tabId);

    // Re-enable input and mark generation as complete
    input.disabled = false;
    input.focus();
    setTabGenerating(tabId, false);
}

async function generateNotebookTitle(tabId, query) {
    const currentSettings = getSettings();
    const backendEndpoint = 'http://localhost:8000/api';
    const llmEndpoint = currentSettings.endpoint || 'https://api.openai.com/v1';
    const modelToUse = currentSettings.model || 'gpt-4';

    try {
        const response = await fetch(`${backendEndpoint}/generate-title`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                query: query,
                endpoint: llmEndpoint,
                token: currentSettings.token || null,
                model: modelToUse
            })
        });

        if (response.ok) {
            const result = await response.json();
            const title = result.title;

            // Update the tab title
            const tab = document.querySelector(`[data-tab-id="${tabId}"]`);
            if (tab) {
                const titleEl = tab.querySelector('.tab-title');
                if (titleEl) {
                    titleEl.textContent = title.toUpperCase();
                }
            }
        }
    } catch (error) {
        console.error('Failed to generate title:', error);
        // Don't show error to user, just keep the default title
    }
}

function getNotebookTypeFromContainer(chatContainer) {
    // Try to get type from data attribute first (for dynamically created notebooks)
    const typeFromData = chatContainer.dataset.notebookType;
    if (typeFromData) {
        return typeFromData;
    }

    // Fallback: Extract notebook type from the container ID (e.g., "messages-command" -> "command")
    const containerId = chatContainer.id;
    if (containerId && containerId.startsWith('messages-')) {
        const type = containerId.replace('messages-', '');
        // Map to notebook type
        if (type === 'command') return 'command';
        if (type.startsWith('agent')) return 'agent';
        if (type.startsWith('code')) return 'code';
        if (type.startsWith('research')) return 'research';
        if (type.startsWith('chat')) return 'chat';
    }
    return 'command'; // Default fallback
}

function getConversationHistory(chatContainer) {
    const messages = [];
    const messageElements = chatContainer.querySelectorAll('.message');

    messageElements.forEach(msg => {
        const label = msg.querySelector('.message-label')?.textContent.toLowerCase();
        const content = msg.querySelector('.message-content')?.textContent;

        if (label && content) {
            if (label === 'user') {
                messages.push({ role: 'user', content: content });
            } else if (label === 'assistant') {
                // Don't include empty or special messages
                if (content.trim() && !content.includes('msg-')) {
                    messages.push({ role: 'assistant', content: content });
                }
            }
        }
    });

    return messages;
}

async function streamChatResponse(messages, chatContainer, notebookType, tabId) {
    const currentSettings = getSettings();
    const backendEndpoint = 'http://localhost:8000/api';
    const llmEndpoint = currentSettings.endpoint || 'https://api.openai.com/v1';

    // Determine which model to use
    let modelToUse = currentSettings.model || 'gpt-4';
    if (notebookType && currentSettings.models && currentSettings.models[notebookType]) {
        modelToUse = currentSettings.models[notebookType];
    }

    try {
        const response = await fetch(`${backendEndpoint}/chat/stream`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                messages: messages,
                notebook_type: notebookType,
                stream: true,
                endpoint: llmEndpoint,
                token: currentSettings.token || null,
                model: modelToUse,
                e2b_key: currentSettings.e2bKey || null,
                serper_key: currentSettings.serperKey || null,
                research_sub_agent_model: currentSettings.researchSubAgentModel || null,
                research_parallel_workers: currentSettings.researchParallelWorkers || null,
                research_max_websites: currentSettings.researchMaxWebsites || null,
                notebook_id: tabId.toString()  // Send unique tab ID for sandbox sessions
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let fullResponse = '';
        let currentMessageEl = null;

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop() || '';

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    const data = JSON.parse(line.slice(6));

                    // Handle different message types from backend
                    if (data.type === 'thinking') {
                        // Assistant thinking - create message if not exists
                        if (!currentMessageEl) {
                            currentMessageEl = createAssistantMessage(chatContainer);
                        }
                        appendToMessage(currentMessageEl, parseMarkdown(data.content));
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'code') {
                        // Code execution result - update the last code cell
                        updateLastCodeCell(chatContainer, data.output, data.error, data.images);
                        currentMessageEl = null;  // Reset for next thinking
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'code_start') {
                        // Code cell starting execution
                        createCodeCell(chatContainer, data.code, '⏳ Executing...', false);
                        currentMessageEl = null;
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'generating') {
                        // Still generating - no action needed

                    } else if (data.type === 'result') {
                        // Notebook result - update command center widget
                        updateActionWidgetWithResult(tabId, data.content, data.figures);

                    } else if (data.type === 'result_preview') {
                        // Show result preview
                        // Replace <figure_x> tags with placeholders BEFORE markdown processing
                        let previewContent = data.content;
                        const figurePlaceholders = {};

                        if (data.figures) {
                            for (const [figureName, figureData] of Object.entries(data.figures)) {
                                const placeholderId = `\n\n__FIGURE_${figureName}__\n\n`;
                                figurePlaceholders[placeholderId.trim()] = figureData;

                                // Handle both <figure_x> self-closing and <figure_x></figure_x> pairs
                                // First replace paired tags, preserving them as block elements
                                const pairedTag = new RegExp(`<${figureName}></${figureName}>`, 'gi');
                                previewContent = previewContent.replace(pairedTag, placeholderId);

                                // Then replace remaining self-closing tags or orphaned closing tags
                                const singleTag = new RegExp(`</?${figureName}>`, 'gi');
                                previewContent = previewContent.replace(singleTag, placeholderId);
                            }
                        }

                        // Process markdown
                        let html = parseMarkdown(previewContent);

                        // Replace placeholders with actual images AFTER markdown processing
                        for (const [placeholderId, figureData] of Object.entries(figurePlaceholders)) {
                            let imageHtml = '';
                            if (figureData.type === 'png' || figureData.type === 'jpeg') {
                                imageHtml = `<img src="data:image/${figureData.type};base64,${figureData.data}" style="max-width: 100%; height: auto; border-radius: 4px; margin: 12px 0; display: block;" onclick="openImageModal(this.src)">`;
                            } else if (figureData.type === 'svg') {
                                imageHtml = `<div style="margin: 12px 0;">${atob(figureData.data)}</div>`;
                            }
                            // Replace both the placeholder with newlines and any paragraph-wrapped version
                            html = html.replace(new RegExp(`<p>${placeholderId}</p>`, 'g'), imageHtml);
                            html = html.replace(new RegExp(placeholderId, 'g'), imageHtml);
                        }

                        // Create result block
                        const resultDiv = document.createElement('div');
                        resultDiv.className = 'research-report';
                        resultDiv.innerHTML = `
                            <div class="report-header">Report</div>
                            <div class="report-content">${html}</div>
                        `;
                        chatContainer.appendChild(resultDiv);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'status') {
                        // Research status update
                        createStatusMessage(chatContainer, data.message, data.iteration, data.total_iterations);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'queries') {
                        // Research queries generated
                        createQueriesMessage(chatContainer, data.queries, data.iteration);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'progress') {
                        // Research progress
                        updateProgress(chatContainer, data.message, data.websites_visited, data.max_websites);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'source') {
                        // Research source found - now includes query grouping
                        createSourceMessage(chatContainer, data);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'query_stats') {
                        // Update query statistics
                        updateQueryStats(data.query_index, {
                            relevant: data.relevant_count,
                            irrelevant: data.irrelevant_count,
                            error: data.error_count
                        });

                    } else if (data.type === 'assessment') {
                        // Research completeness assessment
                        createAssessmentMessage(chatContainer, data.sufficient, data.missing_aspects, data.findings_count, data.reasoning);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'report') {
                        // Final research report
                        createReportMessage(chatContainer, data.content, data.sources_count, data.websites_visited);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'content') {
                        // Regular streaming content (non-code notebooks)
                        if (!currentMessageEl) {
                            currentMessageEl = createAssistantMessage(chatContainer);
                        }
                        fullResponse += data.content;
                        appendToMessage(currentMessageEl, parseMarkdown(fullResponse));
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'launch') {
                        // Tool-based notebook launch from command center
                        const notebookType = data.notebook_type;
                        const initialMessage = data.initial_message;

                        handleActionToken(notebookType, initialMessage, (targetTabId) => {
                            showActionWidget(chatContainer, notebookType, initialMessage, targetTabId);
                        });

                        // Reset current message element so any subsequent thinking starts fresh
                        currentMessageEl = null;

                    } else if (data.type === 'done') {
                        // Check for action tokens in regular notebooks (legacy support)
                        if (fullResponse) {
                            const actionMatch = fullResponse.match(/<action:(agent|code|research|chat)>([\s\S]*?)<\/action>/i);
                            if (actionMatch) {
                                const action = actionMatch[1].toLowerCase();
                                const actionMessage = actionMatch[2].trim();

                                // Remove action token from fullResponse
                                const cleanedResponse = fullResponse.replace(/<action:(agent|code|research|chat)>[\s\S]*?<\/action>/i, '').trim();

                                // Update the display to remove action tags
                                if (cleanedResponse.length === 0 && currentMessageEl) {
                                    currentMessageEl.remove();
                                } else if (currentMessageEl) {
                                    // Clear and replace the entire message content
                                    const messageContent = currentMessageEl.querySelector('.message-content');
                                    if (messageContent) {
                                        messageContent.innerHTML = parseMarkdown(cleanedResponse);
                                    }
                                }

                                handleActionToken(action, actionMessage, (targetTabId) => {
                                    showActionWidget(chatContainer, action, actionMessage, targetTabId);
                                });
                            }
                        }

                    } else if (data.type === 'info') {
                        // Info message (e.g., sandbox restart)
                        const infoDiv = document.createElement('div');
                        infoDiv.className = 'system-message';
                        infoDiv.innerHTML = `<em>${escapeHtml(data.content)}</em>`;
                        infoDiv.style.color = 'var(--theme-accent)';
                        chatContainer.appendChild(infoDiv);
                        chatContainer.scrollTop = chatContainer.scrollHeight;

                    } else if (data.type === 'error') {
                        const errorDiv = document.createElement('div');
                        errorDiv.className = 'message assistant';
                        errorDiv.innerHTML = `
                            <div class="message-label">ERROR</div>
                            <div class="message-content" style="color: #c62828;">${escapeHtml(data.content)}</div>
                        `;
                        chatContainer.appendChild(errorDiv);
                        chatContainer.scrollTop = chatContainer.scrollHeight;
                    }
                }
            }
        }
    } catch (error) {
        const errorDiv = document.createElement('div');
        errorDiv.className = 'message assistant';
        errorDiv.innerHTML = `
            <div class="message-label">ERROR</div>
            <div class="message-content" style="color: #c62828;">Connection error: ${escapeHtml(error.message)}</div>
        `;
        chatContainer.appendChild(errorDiv);
        if (tabId) {
            setTabGenerating(tabId, false);
        }
    }
}

function createAssistantMessage(chatContainer) {
    const msg = document.createElement('div');
    msg.className = 'message assistant';
    msg.innerHTML = `
        <div class="message-label">ASSISTANT</div>
        <div class="message-content"></div>
    `;
    chatContainer.appendChild(msg);
    return msg;
}

function appendToMessage(messageEl, content) {
    const contentEl = messageEl.querySelector('.message-content');
    if (contentEl) {
        contentEl.innerHTML = content;
    }
}

function createCodeCell(chatContainer, code, output, isError) {
    const codeCell = document.createElement('div');
    codeCell.className = 'code-cell';

    let outputHtml = '';
    if (output) {
        outputHtml = `<div class="code-cell-output${isError ? ' error' : ''}">${escapeHtml(output)}</div>`;
    }

    codeCell.innerHTML = `
        <div class="code-cell-label">CODE</div>
        <div class="code-cell-code"><pre><code class="language-python">${escapeHtml(code)}</code></pre></div>
        ${outputHtml}
    `;
    chatContainer.appendChild(codeCell);

    // Apply syntax highlighting
    if (typeof Prism !== 'undefined') {
        const codeBlock = codeCell.querySelector('code.language-python');
        if (codeBlock) {
            Prism.highlightElement(codeBlock);
        }
    }
}

function updateLastCodeCell(chatContainer, output, isError, images) {
    const codeCells = chatContainer.querySelectorAll('.code-cell');
    if (codeCells.length === 0) return;

    const lastCell = codeCells[codeCells.length - 1];

    // Remove existing output if any
    const existingOutput = lastCell.querySelector('.code-cell-output');
    if (existingOutput) {
        existingOutput.remove();
    }

    // Add images if any
    if (images && images.length > 0) {
        for (const img of images) {
            const imgDiv = document.createElement('div');
            imgDiv.className = 'code-cell-image';

            // Add figure label if available
            if (img.name) {
                const label = document.createElement('div');
                label.className = 'figure-label';
                label.textContent = img.name;
                imgDiv.appendChild(label);
            }

            if (img.type === 'png' || img.type === 'jpeg') {
                const imgEl = document.createElement('img');
                imgEl.src = `data:image/${img.type};base64,${img.data}`;
                imgDiv.appendChild(imgEl);
            } else if (img.type === 'svg') {
                const svgContainer = document.createElement('div');
                svgContainer.innerHTML = atob(img.data);
                imgDiv.appendChild(svgContainer);
            }

            lastCell.appendChild(imgDiv);
        }
    }

    // Add text output
    if (output) {
        const outputDiv = document.createElement('div');
        outputDiv.className = `code-cell-output${isError ? ' error' : ''}`;
        outputDiv.textContent = output;
        lastCell.appendChild(outputDiv);
    }
}

function showActionWidget(chatContainer, action, message, targetTabId) {
    const widget = document.createElement('div');
    widget.className = 'action-widget running';  // Add 'running' class for animation
    widget.dataset.targetTabId = targetTabId;
    widget.innerHTML = `
        <div class="action-widget-clickable" style="cursor: pointer;">
            <div class="action-widget-header">
                <span class="action-widget-icon">→</span>
                <span class="action-widget-text">Opening ${action.toUpperCase()} notebook</span>
                <span class="action-widget-type">${action}</span>
            </div>
            <div class="action-widget-message">${escapeHtml(message)}</div>
        </div>
    `;

    // Make header and message clickable to jump to the notebook
    const clickableArea = widget.querySelector('.action-widget-clickable');

    const clickHandler = () => {
        switchToTab(parseInt(targetTabId));
    };

    clickableArea.addEventListener('click', clickHandler);

    chatContainer.appendChild(widget);
    chatContainer.scrollTop = chatContainer.scrollHeight;

    // Store widget for later updates
    actionWidgets[targetTabId] = widget;
}

function updateActionWidgetWithResult(tabId, resultContent, figures) {
    const widget = actionWidgets[tabId];
    if (!widget) return;

    // Remove running animation and update status text
    widget.classList.remove('running');

    const statusText = widget.querySelector('.action-widget-text');
    if (statusText) {
        // Remove trailing dots and change text
        statusText.textContent = statusText.textContent.replace('Opening', 'Completed').replace(/\.+$/, '');
    }

    // Replace <figure_x> tags with placeholders BEFORE markdown processing
    let processedContent = resultContent;
    const figurePlaceholders = {};

    if (figures) {
        for (const [figureName, figureData] of Object.entries(figures)) {
            const placeholderId = `\n\n__FIGURE_${figureName}__\n\n`;
            figurePlaceholders[placeholderId.trim()] = figureData;

            // Handle both <figure_x> self-closing and <figure_x></figure_x> pairs
            // First replace paired tags, preserving them as block elements
            const pairedTag = new RegExp(`<${figureName}></${figureName}>`, 'gi');
            processedContent = processedContent.replace(pairedTag, placeholderId);

            // Then replace remaining self-closing tags or orphaned closing tags
            const singleTag = new RegExp(`</?${figureName}>`, 'gi');
            processedContent = processedContent.replace(singleTag, placeholderId);
        }
    }

    // Process markdown
    let html = parseMarkdown(processedContent);

    // Replace placeholders with actual images AFTER markdown processing
    for (const [placeholderId, figureData] of Object.entries(figurePlaceholders)) {
        let imageHtml = '';
        if (figureData.type === 'png' || figureData.type === 'jpeg') {
            imageHtml = `<img src="data:image/${figureData.type};base64,${figureData.data}" style="max-width: 100%; height: auto; border-radius: 4px; margin: 12px 0; display: block;" onclick="openImageModal(this.src)">`;
        } else if (figureData.type === 'svg') {
            imageHtml = `<div style="margin: 12px 0;">${atob(figureData.data)}</div>`;
        }
        // Replace both the placeholder with newlines and any paragraph-wrapped version
        html = html.replace(new RegExp(`<p>${placeholderId}</p>`, 'g'), imageHtml);
        html = html.replace(new RegExp(placeholderId, 'g'), imageHtml);
    }

    // Add result section with header
    const resultDiv = document.createElement('div');
    resultDiv.className = 'action-widget-result';
    resultDiv.innerHTML = `
        <div class="action-widget-result-header">RESULT</div>
        ${html}
    `;
    widget.appendChild(resultDiv);
}

function handleActionToken(action, message, callback) {
    // Open the notebook with the extracted message as initial prompt
    // Don't auto-switch to the new tab (autoSwitch = false)
    setTimeout(() => {
        const tabId = createNotebookTab(action, message, false);
        if (callback) {
            callback(tabId);
        }
    }, 500);
}

function setTabGenerating(tabId, isGenerating) {
    const tab = document.querySelector(`[data-tab-id="${tabId}"]`);
    if (!tab) return;

    const statusIndicator = tab.querySelector('.tab-status');
    if (!statusIndicator) return;

    if (isGenerating) {
        statusIndicator.style.display = 'block';
        statusIndicator.classList.add('generating');
    } else {
        statusIndicator.classList.remove('generating');
        // Keep visible but stop animation
        setTimeout(() => {
            statusIndicator.style.display = 'none';
        }, 300);
    }
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function parseMarkdown(text) {
    // Comprehensive markdown parser
    let html = escapeHtml(text);

    // Remove any literal <br> tags that came through (convert to spaces in tables, newlines elsewhere)
    // We'll handle this more carefully after table processing

    // Code blocks (```language\ncode\n```)
    html = html.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
        return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code (`code`)
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Links [text](url) - process before bold/italic to avoid conflicts
    html = html.replace(/\[([^\]]+)\]\(([^\)]+)\)/g, (match, text, url) => {
        return `<a href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;
    });

    // Bold (**text**)
    html = html.replace(/\*\*([^\*]+)\*\*/g, '<strong>$1</strong>');

    // Italic (*text*)
    html = html.replace(/\*([^\*]+)\*/g, '<em>$1</em>');

    // Tables (before paragraph processing)
    // First, clean up <br> tags in table cells
    // Changed + to * to make data rows optional (allows tables with just headers)
    html = html.replace(/(\|.+\|[\r\n]+)(\|[\s:|-]+\|[\r\n]+)((?:\|.+\|[\r\n]*)*)/g, (match, header, separator, rows) => {
        // Clean escaped <br> tags in header and rows
        const cleanedHeader = header.replace(/&lt;br&gt;/gi, ' ');
        const cleanedRows = rows.replace(/&lt;br&gt;/gi, ' ');

        // Split header and keep empty cells (don't filter them out)
        const headerParts = cleanedHeader.trim().split('|');
        // Remove first and last empty elements (from leading/trailing |)
        if (headerParts.length > 0 && headerParts[0].trim() === '') headerParts.shift();
        if (headerParts.length > 0 && headerParts[headerParts.length - 1].trim() === '') headerParts.pop();
        const headerCells = headerParts.map(cell =>
            `<th>${cell.trim()}</th>`
        ).join('');

        // Only process rows if they exist
        let rowsHtml = '';
        if (cleanedRows.trim()) {
            rowsHtml = cleanedRows.trim().split('\n').map(row => {
                const rowParts = row.trim().split('|');
                // Remove first and last empty elements (from leading/trailing |)
                if (rowParts.length > 0 && rowParts[0].trim() === '') rowParts.shift();
                if (rowParts.length > 0 && rowParts[rowParts.length - 1].trim() === '') rowParts.pop();
                const cells = rowParts.map(cell =>
                    `<td>${cell.trim()}</td>`
                ).join('');
                return cells ? `<tr>${cells}</tr>` : '';
            }).filter(row => row).join('');
        }

        // Add newline after table to preserve line breaks with following content
        return `<table class="markdown-table"><thead><tr>${headerCells}</tr></thead><tbody>${rowsHtml}</tbody></table>\n`;
    });

    // Now clean up any remaining <br> tags (convert to newlines for paragraph processing)
    html = html.replace(/&lt;br&gt;/gi, '\n');

    // Split into lines for processing
    const lines = html.split('\n');
    const processedLines = [];
    let i = 0;

    while (i < lines.length) {
        const line = lines[i].trim();

        // Skip empty lines
        if (!line) {
            i++;
            continue;
        }

        // Skip horizontal rules / separator lines (lines with only dashes, possibly with spaces)
        if (line.match(/^[\s-]+$/)) {
            i++;
            continue;
        }

        // Don't process special elements
        if (line.startsWith('<pre>') || line.startsWith('<table') || line.startsWith('__FIGURE_')) {
            processedLines.push(line);
            i++;
            continue;
        }

        // Check for headings (must start with ###, ##, or # followed by space or content)
        const h3Match = line.match(/^###\s*(.*)$/);
        if (h3Match) {
            processedLines.push(`<h3>${h3Match[1]}</h3>`);
            i++;
            continue;
        }

        const h2Match = line.match(/^##\s*(.*)$/);
        if (h2Match) {
            processedLines.push(`<h2>${h2Match[1]}</h2>`);
            i++;
            continue;
        }

        const h1Match = line.match(/^#\s*(.*)$/);
        if (h1Match) {
            processedLines.push(`<h1>${h1Match[1]}</h1>`);
            i++;
            continue;
        }

        // Check for unordered list
        if (line.match(/^[-*+]\s/)) {
            const listItems = [];
            while (i < lines.length && lines[i].trim().match(/^[-*+]\s/)) {
                const match = lines[i].trim().match(/^[-*+]\s(.+)$/);
                if (match) listItems.push(`<li>${match[1]}</li>`);
                i++;
            }
            processedLines.push(`<ul>${listItems.join('')}</ul>`);
            continue;
        }

        // Check for ordered list
        if (line.match(/^\d+\.\s/)) {
            const listItems = [];
            while (i < lines.length && lines[i].trim().match(/^\d+\.\s/)) {
                const match = lines[i].trim().match(/^\d+\.\s(.+)$/);
                if (match) listItems.push(`<li>${match[1]}</li>`);
                i++;
            }
            processedLines.push(`<ol>${listItems.join('')}</ol>`);
            continue;
        }

        // Collect paragraph lines (until we hit a blank line or special element)
        const paragraphLines = [];
        while (i < lines.length) {
            const currentLine = lines[i].trim();

            // Stop at blank line
            if (!currentLine) break;

            // Stop at special elements
            if (currentLine.startsWith('<pre>') ||
                currentLine.startsWith('<table') ||
                currentLine.startsWith('__FIGURE_') ||
                currentLine.match(/^#{1,3}\s*/) ||
                currentLine.match(/^[-*+]\s/) ||
                currentLine.match(/^\d+\.\s/)) {
                break;
            }

            paragraphLines.push(currentLine);
            i++;
        }

        if (paragraphLines.length > 0) {
            processedLines.push(`<p>${paragraphLines.join(' ')}</p>`);
        }
    }

    return processedLines.join('\n');
}

// Settings management
function loadSettings() {
    // Try to load from localStorage first
    const savedSettings = localStorage.getItem('productive_settings');
    if (savedSettings) {
        try {
            settings = JSON.parse(savedSettings);
        } catch (e) {
            console.error('Failed to parse settings:', e);
        }
    }
}

function openSettings() {
    // Populate the settings form
    document.getElementById('setting-endpoint').value = settings.endpoint || '';
    document.getElementById('setting-token').value = settings.token || '';
    document.getElementById('setting-model').value = settings.model || 'gpt-4';
    document.getElementById('setting-e2b-key').value = settings.e2bKey || '';
    document.getElementById('setting-serper-key').value = settings.serperKey || '';

    // Populate notebook-specific models
    document.getElementById('setting-model-agent').value = settings.models?.agent || '';
    document.getElementById('setting-model-code').value = settings.models?.code || '';
    document.getElementById('setting-model-research').value = settings.models?.research || '';
    document.getElementById('setting-model-chat').value = settings.models?.chat || '';
    document.getElementById('setting-research-sub-agent-model').value = settings.researchSubAgentModel || '';
    document.getElementById('setting-research-parallel-workers').value = settings.researchParallelWorkers || '';
    document.getElementById('setting-research-max-websites').value = settings.researchMaxWebsites || '';

    // Set theme color
    const themeColor = settings.themeColor || 'forest';
    document.getElementById('setting-theme-color').value = themeColor;

    // Update selected theme in picker
    const themePicker = document.getElementById('theme-color-picker');
    if (themePicker) {
        themePicker.querySelectorAll('.theme-option').forEach(opt => {
            opt.classList.remove('selected');
            if (opt.dataset.theme === themeColor) {
                opt.classList.add('selected');
            }
        });
    }

    // Clear any status message
    const status = document.getElementById('settingsStatus');
    status.className = 'settings-status';
    status.textContent = '';

    // Switch to settings view
    switchToTab('settings');
}

function saveSettings() {
    // Get values from form
    const endpoint = document.getElementById('setting-endpoint').value.trim();
    const token = document.getElementById('setting-token').value.trim();
    const model = document.getElementById('setting-model').value.trim();
    const e2bKey = document.getElementById('setting-e2b-key').value.trim();
    const serperKey = document.getElementById('setting-serper-key').value.trim();

    // Get notebook-specific models
    const modelAgent = document.getElementById('setting-model-agent').value.trim();
    const modelCode = document.getElementById('setting-model-code').value.trim();
    const modelResearch = document.getElementById('setting-model-research').value.trim();
    const modelChat = document.getElementById('setting-model-chat').value.trim();
    const researchSubAgentModel = document.getElementById('setting-research-sub-agent-model').value.trim();
    const researchParallelWorkers = document.getElementById('setting-research-parallel-workers').value.trim();
    const researchMaxWebsites = document.getElementById('setting-research-max-websites').value.trim();
    const themeColor = document.getElementById('setting-theme-color').value || 'forest';

    // Validate endpoint
    if (!endpoint) {
        showSettingsStatus('LLM Endpoint is required', 'error');
        return;
    }

    // Validate model
    if (!model) {
        showSettingsStatus('Model name is required', 'error');
        return;
    }

    // Update settings
    settings.endpoint = endpoint;
    settings.token = token;
    settings.model = model;
    settings.e2bKey = e2bKey;
    settings.serperKey = serperKey;
    settings.researchSubAgentModel = researchSubAgentModel;
    settings.researchParallelWorkers = researchParallelWorkers ? parseInt(researchParallelWorkers) : null;
    settings.researchMaxWebsites = researchMaxWebsites ? parseInt(researchMaxWebsites) : null;
    settings.themeColor = themeColor;
    settings.models = {
        agent: modelAgent,
        code: modelCode,
        research: modelResearch,
        chat: modelChat
    };

    // Save to localStorage
    localStorage.setItem('productive_settings', JSON.stringify(settings));

    // Apply theme
    applyTheme(themeColor);

    // Show success message
    showSettingsStatus('Settings saved successfully', 'success');

    // Go back to command center after a short delay
    setTimeout(() => {
        switchToTab(0);
    }, 1000);
}

function showSettingsStatus(message, type) {
    const status = document.getElementById('settingsStatus');
    status.textContent = message;
    status.className = `settings-status ${type}`;
}

// Theme colors mapping
const themeColors = {
    forest: {
        border: '#1b5e20',
        bg: '#e8f5e9',
        hoverBg: '#c8e6c9',
        accent: '#1b5e20'
    },
    sapphire: {
        border: '#0d47a1',
        bg: '#e3f2fd',
        hoverBg: '#bbdefb',
        accent: '#0d47a1'
    },
    ocean: {
        border: '#00796b',
        bg: '#e0f2f1',
        hoverBg: '#b2dfdb',
        accent: '#004d40'
    },
    midnight: {
        border: '#283593',
        bg: '#e8eaf6',
        hoverBg: '#c5cae9',
        accent: '#1a237e'
    },
    steel: {
        border: '#455a64',
        bg: '#eceff1',
        hoverBg: '#cfd8dc',
        accent: '#263238'
    },
    depths: {
        border: '#01579b',
        bg: '#e3f2fd',
        hoverBg: '#bbdefb',
        accent: '#01579b'
    },
    ember: {
        border: '#b71c1c',
        bg: '#fbe9e7',
        hoverBg: '#ffccbc',
        accent: '#b71c1c'
    }
};

function applyTheme(themeName) {
    const theme = themeColors[themeName] || themeColors.forest;
    const root = document.documentElement;

    // Set CSS custom properties for the theme
    root.style.setProperty('--theme-border', theme.border);
    root.style.setProperty('--theme-bg', theme.bg);
    root.style.setProperty('--theme-hover-bg', theme.hoverBg);
    root.style.setProperty('--theme-accent', theme.accent);
}

// Export settings for use in API calls
function getSettings() {
    return settings;
}

// Sandbox management for code notebooks
async function startSandbox(tabId) {
    const currentSettings = getSettings();
    const backendEndpoint = 'http://localhost:8000/api';

    if (!currentSettings.e2bKey) {
        console.log('No E2B key configured, skipping sandbox start');
        return;
    }

    // Add a status message to the notebook
    const uniqueId = `code-${tabId}`;
    const chatContainer = document.getElementById(`messages-${uniqueId}`);
    if (chatContainer) {
        const statusMsg = document.createElement('div');
        statusMsg.className = 'system-message';
        statusMsg.innerHTML = '<em>⚙️ Starting sandbox...</em>';
        chatContainer.appendChild(statusMsg);
    }

    try {
        const response = await fetch(`${backendEndpoint}/sandbox/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: tabId.toString(),
                e2b_key: currentSettings.e2bKey
            })
        });

        const result = await response.json();

        // Update status message
        if (chatContainer) {
            const statusMsg = chatContainer.querySelector('.system-message');
            if (statusMsg) {
                if (result.success) {
                    statusMsg.innerHTML = '<em>✓ Sandbox ready</em>';
                    statusMsg.style.color = 'var(--theme-accent)';
                } else {
                    statusMsg.innerHTML = `<em>⚠ Sandbox error: ${result.error}</em>`;
                    statusMsg.style.color = '#c62828';
                }
            }
        }
    } catch (error) {
        console.error('Failed to start sandbox:', error);
        if (chatContainer) {
            const statusMsg = chatContainer.querySelector('.system-message');
            if (statusMsg) {
                statusMsg.innerHTML = `<em>⚠ Failed to start sandbox: ${error.message}</em>`;
                statusMsg.style.color = '#c62828';
            }
        }
    }
}

async function stopSandbox(tabId) {
    const backendEndpoint = 'http://localhost:8000/api';

    try {
        await fetch(`${backendEndpoint}/sandbox/stop`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: tabId.toString()
            })
        });
    } catch (error) {
        console.error('Failed to stop sandbox:', error);
    }
}

// Image modal for click-to-zoom
function openImageModal(src) {
    // Create modal if it doesn't exist
    let modal = document.getElementById('imageModal');
    if (!modal) {
        modal = document.createElement('div');
        modal.id = 'imageModal';
        modal.style.cssText = `
            display: none;
            position: fixed;
            z-index: 10000;
            left: 0;
            top: 0;
            width: 100%;
            height: 100%;
            background-color: rgba(0, 0, 0, 0.9);
            cursor: pointer;
        `;
        modal.onclick = function() {
            modal.style.display = 'none';
        };

        const img = document.createElement('img');
        img.id = 'imageModalContent';
        img.style.cssText = `
            margin: auto;
            display: block;
            max-width: 95%;
            max-height: 95%;
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
        `;
        modal.appendChild(img);
        document.body.appendChild(modal);
    }

    // Show modal with image
    const modalImg = document.getElementById('imageModalContent');
    modalImg.src = src;
    modal.style.display = 'block';
}
