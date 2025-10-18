// State management
let tabCounter = 1;
let activeTabId = 0;
let settings = {
    endpoint: 'https://api.openai.com/v1',
    token: '',
    model: 'gpt-4'
};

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

    // Clear input and disable it during processing
    input.value = '';
    input.disabled = true;

    // Set tab to generating state
    setTabGenerating(tabId, true);

    // Create unique ID for this message
    const messageId = `msg-${tabId}-${Date.now()}`;

    // Create assistant message container
    const assistantMsg = document.createElement('div');
    assistantMsg.className = 'message assistant';
    assistantMsg.innerHTML = `
        <div class="message-label">ASSISTANT</div>
        <div class="message-content" id="${messageId}"></div>
    `;
    chatContainer.appendChild(assistantMsg);
    chatContainer.scrollTop = chatContainer.scrollHeight;

    // Determine notebook type from chat container ID
    const notebookType = getNotebookTypeFromContainer(chatContainer);

    // Get conversation history (including the just-added user message)
    const messages = getConversationHistory(chatContainer);

    // Stream response from backend
    await streamChatResponse(messageId, messages, chatContainer, notebookType, tabId);

    // Re-enable input and mark generation as complete
    input.disabled = false;
    input.focus();
    setTabGenerating(tabId, false);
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
                // Don't include the currently streaming message
                if (!content.includes('streaming-content-')) {
                    messages.push({ role: 'assistant', content: content });
                }
            }
        }
    });

    return messages;
}

async function streamChatResponse(messageId, messages, chatContainer, notebookType, tabId) {
    const streamingContent = document.getElementById(messageId);
    if (!streamingContent) return;

    const currentSettings = getSettings();
    const backendEndpoint = 'http://localhost:8000/api';  // Our FastAPI backend
    const llmEndpoint = currentSettings.endpoint || 'https://api.openai.com/v1';  // User's LLM endpoint

    try {
        const response = await fetch(`${backendEndpoint}/chat/stream`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                messages: messages,
                notebook_type: notebookType,
                stream: true,
                endpoint: llmEndpoint,
                token: currentSettings.token || null,
                model: currentSettings.model || 'gpt-4'
            })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let fullResponse = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop() || '';

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    const data = JSON.parse(line.slice(6));

                    if (data.type === 'content') {
                        fullResponse += data.content;
                        streamingContent.innerHTML = parseMarkdown(fullResponse);
                        chatContainer.scrollTop = chatContainer.scrollHeight;
                    } else if (data.type === 'done') {
                        // Check for new action token format: <action:type>message</action>
                        const actionMatch = fullResponse.match(/<action:(agent|code|research|chat)>([\s\S]*?)<\/action>/i);
                        if (actionMatch) {
                            const action = actionMatch[1].toLowerCase();
                            const actionMessage = actionMatch[2].trim();

                            // Remove action token from display
                            fullResponse = fullResponse.replace(/<action:(agent|code|research|chat)>[\s\S]*?<\/action>/i, '').trim();

                            // If the response is empty after removing action token, remove the entire assistant message
                            if (fullResponse.length === 0) {
                                const assistantMsg = streamingContent.closest('.message.assistant');
                                if (assistantMsg) {
                                    assistantMsg.remove();
                                }
                            } else {
                                streamingContent.innerHTML = parseMarkdown(fullResponse);
                            }

                            // Handle action and get the tab ID, then show widget with that ID
                            handleActionToken(action, actionMessage, (targetTabId) => {
                                showActionWidget(chatContainer, action, actionMessage, targetTabId);
                            });
                        }
                    } else if (data.type === 'error') {
                        streamingContent.innerHTML = `<span style="color: #c62828;">Error: ${escapeHtml(data.content)}</span>`;
                    }
                }
            }
        }
    } catch (error) {
        streamingContent.textContent = `Connection error: ${error.message}. Check that the backend is running and the endpoint is correct in settings.`;
        streamingContent.style.color = '#c62828';
        // Clear generating state on error
        if (tabId) {
            setTabGenerating(tabId, false);
        }
    }
}

function showActionWidget(chatContainer, action, message, targetTabId) {
    const widget = document.createElement('div');
    widget.className = 'action-widget';
    widget.style.cursor = 'pointer';
    widget.dataset.targetTabId = targetTabId;
    widget.innerHTML = `
        <div class="action-widget-header">
            <span class="action-widget-icon">→</span>
            <span class="action-widget-text">Opening ${action.toUpperCase()} notebook...</span>
            <span class="action-widget-type">${action}</span>
        </div>
        <div class="action-widget-message">"${escapeHtml(message)}"</div>
    `;

    // Make widget clickable to jump to the notebook
    widget.addEventListener('click', () => {
        switchToTab(parseInt(targetTabId));
    });

    chatContainer.appendChild(widget);
    chatContainer.scrollTop = chatContainer.scrollHeight;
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
    // Simple markdown parser for code blocks and inline code
    let html = escapeHtml(text);

    // Code blocks (```language\ncode\n```)
    html = html.replace(/```(\w+)?\n([\s\S]*?)```/g, (match, lang, code) => {
        return `<pre><code>${code.trim()}</code></pre>`;
    });

    // Inline code (`code`)
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

    // Bold (**text**)
    html = html.replace(/\*\*([^\*]+)\*\*/g, '<strong>$1</strong>');

    // Italic (*text*)
    html = html.replace(/\*([^\*]+)\*/g, '<em>$1</em>');

    return html;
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

    // Save to localStorage
    localStorage.setItem('productive_settings', JSON.stringify(settings));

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

// Export settings for use in API calls
function getSettings() {
    return settings;
}
