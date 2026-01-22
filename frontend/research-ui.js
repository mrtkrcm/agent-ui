// Research UI - Grouped by queries with stats and toggle

let researchContainer = null;
let currentQueries = [];
let queryData = {};  // query_index -> {sources: [], stats: {}}
let showIrrelevant = false;  // Toggle state

function getOrCreateResearchContainer(chatContainer) {
    // Check if container exists and is in the DOM
    if (researchContainer && chatContainer.contains(researchContainer)) {
        console.log('[research-ui] getOrCreateResearchContainer: reusing existing container');
        return researchContainer;
    }

    // If container exists but in a different chatContainer, we need a new one
    // This happens when switching between research tabs
    if (researchContainer) {
        console.log('[research-ui] getOrCreateResearchContainer: container exists but not in current chatContainer, creating new');
        // Reset state since we're starting fresh in a new container
        queryData = {};
        currentQueries = [];
    }

    // Create new container
    researchContainer = document.createElement('div');
    researchContainer.className = 'research-container message assistant';
    researchContainer.innerHTML = `
        <div class="research-header">
            <span class="research-header-title">RESEARCH</span>
        </div>
        <div class="research-body">
            <div class="queries-section-header">
                <span class="queries-title">Search queries:</span>
                <label class="toggle-irrelevant-label">
                    <input type="checkbox" id="toggle-irrelevant-checkbox" onchange="toggleIrrelevantSources()">
                    <span>Show irrelevant</span>
                </label>
            </div>
            <div class="queries-tree-container"></div>
            <div class="research-reasoning-section"></div>
        </div>
    `;
    chatContainer.appendChild(researchContainer);

    console.log('[research-ui] getOrCreateResearchContainer: created new container');
    return researchContainer;
}

function createStatusMessage(chatContainer, message) {
    // Status messages are no longer needed with the new design
}

function createQueriesMessage(chatContainer, queries, iteration) {
    // Calculate the starting index for new queries (accumulate, don't reset)
    const startIdx = currentQueries.length;

    console.log('[research-ui] createQueriesMessage:', { queries, iteration, startIdx, existingQueries: currentQueries.length });

    // Append new queries to existing list
    currentQueries = currentQueries.concat(queries);

    // Initialize query data for new queries only
    queries.forEach((query, idx) => {
        const globalIdx = startIdx + idx;
        queryData[globalIdx] = {
            query: query,
            sources: [],
            stats: { relevant: 0, irrelevant: 0, error: 0 }
        };
    });

    const container = getOrCreateResearchContainer(chatContainer);
    const treeContainer = container.querySelector('.queries-tree-container');
    const checkbox = container.querySelector('#toggle-irrelevant-checkbox');

    // Update checkbox state
    if (checkbox) {
        checkbox.checked = showIrrelevant;
    }

    // Re-render full tree with all accumulated queries
    let html = '';
    currentQueries.forEach((query, idx) => {
        const isLast = idx === currentQueries.length - 1;
        const stats = queryData[idx]?.stats || { relevant: 0, irrelevant: 0, error: 0 };
        html += `
            <div class="query-tree ${isLast ? 'last' : ''}" id="query-group-${idx}">
                <div class="query-node">
                    <span class="query-text">${parseMarkdown(query)}</span>
                    <span class="query-stats" id="query-stats-${idx}">${stats.relevant} relevant / ${stats.irrelevant} not relevant / ${stats.error} failed</span>
                </div>
                <div class="query-sources-tree" id="query-sources-${idx}"></div>
            </div>
        `;
    });

    treeContainer.innerHTML = html;

    // Re-render sources for existing queries (they got wiped by innerHTML)
    Object.keys(queryData).forEach(queryIdx => {
        renderQuerySources(parseInt(queryIdx));
    });
}

function createSourceMessage(chatContainer, data) {
    // data includes: query_index, query_text, title, url, analysis, is_relevant, is_error, error_message

    const queryIdx = data.query_index;

    console.log('[research-ui] createSourceMessage:', { queryIdx, title: data.title, is_relevant: data.is_relevant });

    // Skip browse_webpage results with query_index -1 (they don't belong to a query group)
    // Or we could create a special "Browse" group for them
    if (queryIdx < 0) {
        // For now, skip browse results in the query tree
        // They're still tracked in findings on the backend
        return;
    }

    // Store source data
    if (!queryData[queryIdx]) {
        // This can happen if source arrives before queries event (shouldn't normally happen)
        // or if there's a query_index mismatch
        console.log('[research-ui] Creating queryData for index', queryIdx);
        queryData[queryIdx] = {
            query: data.query_text,
            sources: [],
            stats: { relevant: 0, irrelevant: 0, error: 0 }
        };

        // Also need to add to currentQueries and re-render if this is a new query
        if (!currentQueries[queryIdx]) {
            // Expand currentQueries array if needed
            while (currentQueries.length <= queryIdx) {
                currentQueries.push(null);
            }
            currentQueries[queryIdx] = data.query_text;

            // Re-render the query tree to include this new query
            const container = getOrCreateResearchContainer(chatContainer);
            const treeContainer = container.querySelector('.queries-tree-container');
            if (treeContainer) {
                renderFullQueryTree(treeContainer);
            }
        }
    }

    queryData[queryIdx].sources.push(data);
    console.log('[research-ui] queryData[' + queryIdx + '].sources now has', queryData[queryIdx].sources.length, 'items');

    // Always render sources (DR-TULU considers all results relevant)
    renderQuerySources(queryIdx);
}

function renderFullQueryTree(treeContainer) {
    // Re-render the full query tree
    let html = '';
    currentQueries.forEach((query, idx) => {
        if (!query) return;  // Skip null entries
        const isLast = idx === currentQueries.length - 1;
        const stats = queryData[idx]?.stats || { relevant: 0, irrelevant: 0, error: 0 };
        html += `
            <div class="query-tree ${isLast ? 'last' : ''}" id="query-group-${idx}">
                <div class="query-node">
                    <span class="query-text">${parseMarkdown(query)}</span>
                    <span class="query-stats" id="query-stats-${idx}">${stats.relevant} relevant / ${stats.irrelevant} not relevant / ${stats.error} failed</span>
                </div>
                <div class="query-sources-tree" id="query-sources-${idx}"></div>
            </div>
        `;
    });

    treeContainer.innerHTML = html;

    // Re-render sources for all queries
    Object.keys(queryData).forEach(queryIdx => {
        renderQuerySources(parseInt(queryIdx));
    });
}

function updateQueryStats(queryIdx, stats) {
    // Update stored stats
    if (queryData[queryIdx]) {
        queryData[queryIdx].stats = stats;
    }

    // Update stats display
    const statsEl = document.getElementById(`query-stats-${queryIdx}`);
    if (statsEl) {
        const parts = [
            `<span class="stat-relevant">${stats.relevant} relevant</span>`,
            `<span class="stat-irrelevant">${stats.irrelevant} not relevant</span>`,
            `<span class="stat-error">${stats.error} failed</span>`
        ];
        statsEl.innerHTML = parts.join(' / ');
    }
}

function renderQuerySources(queryIdx) {
    const sourcesContainer = document.getElementById(`query-sources-${queryIdx}`);
    console.log('[research-ui] renderQuerySources:', { queryIdx, containerFound: !!sourcesContainer, hasData: !!queryData[queryIdx] });

    if (!sourcesContainer || !queryData[queryIdx]) return;

    const sources = queryData[queryIdx].sources;

    // Filter sources based on toggle
    const visibleSources = showIrrelevant ? sources : sources.filter(s => s.is_relevant);

    console.log('[research-ui] renderQuerySources:', { totalSources: sources.length, visibleSources: visibleSources.length, showIrrelevant });

    if (visibleSources.length === 0) {
        sourcesContainer.innerHTML = '';
        return;
    }

    let html = '';
    visibleSources.forEach((source, idx) => {
        const sourceId = `source-${queryIdx}-${idx}`;
        const isLast = idx === visibleSources.length - 1;

        // Determine status icon and class
        let statusIcon, statusClass;
        if (source.is_error) {
            statusIcon = '✗';
            statusClass = 'status-error';
        } else if (source.is_relevant) {
            statusIcon = '✓';
            statusClass = 'status-relevant';
        } else {
            statusIcon = '○';
            statusClass = 'status-irrelevant';
        }

        html += `
            <div class="source-tree-node ${isLast ? 'last' : ''}">
                <div class="source-tree-line">
                    <span class="source-status ${statusClass}">${statusIcon}</span>
                    <span class="source-title">${escapeHtml(source.title)}</span>
                    <span class="source-controls">
                        <button class="source-control-btn toggle-btn" onclick="toggleSourceAnalysis('${sourceId}')" title="Toggle summary">+</button>
                        <a href="${escapeHtml(source.url)}" target="_blank" class="source-control-btn link-btn" title="Open link">→</a>
                    </span>
                </div>
                <div class="source-tree-content" id="${sourceId}">
                    ${parseMarkdown(source.analysis)}
                </div>
            </div>
        `;
    });

    sourcesContainer.innerHTML = html;
}

function toggleSourceAnalysis(sourceId) {
    const content = document.getElementById(sourceId);
    if (!content) return;

    const toggleBtn = content.previousElementSibling.querySelector('.toggle-btn');

    if (content.classList.contains('expanded')) {
        content.classList.remove('expanded');
        toggleBtn.textContent = '+';
    } else {
        content.classList.add('expanded');
        toggleBtn.textContent = '−';
    }
}

function toggleIrrelevantSources() {
    showIrrelevant = !showIrrelevant;

    // Update button text
    const btn = document.querySelector('.toggle-irrelevant-btn');
    if (btn) {
        btn.textContent = showIrrelevant ? 'Hide irrelevant sources' : 'Show irrelevant sources';
    }

    // Re-render all queries
    Object.keys(queryData).forEach(queryIdx => {
        renderQuerySources(parseInt(queryIdx));
    });
}

function updateProgress(chatContainer, message, websitesVisited, maxWebsites) {
    // Progress is now tracked per query via stats, so this is less important
    // But we can still update the header
    const container = getOrCreateResearchContainer(chatContainer);
    const header = container.querySelector('.research-title');
    if (websitesVisited !== undefined && maxWebsites !== undefined) {
        header.textContent = `Research in progress... (${websitesVisited}/${maxWebsites} pages analyzed)`;
    }
}

function createAssessmentMessage(chatContainer, sufficient, missingAspects, findingsCount, reasoning) {
    const container = getOrCreateResearchContainer(chatContainer);
    const reasoningSection = container.querySelector('.research-reasoning-section');

    let reasoningText = '';
    if (reasoning) {
        reasoningText = reasoning;
    } else if (sufficient) {
        reasoningText = `Research complete - ${findingsCount} relevant sources found. Generating final report...`;
    } else {
        reasoningText = `Continuing research - ${findingsCount} relevant sources found. Missing: ${missingAspects.join(', ')}`;
    }

    reasoningSection.innerHTML = `<div class="research-reasoning">${parseMarkdown(reasoningText)}</div>`;
}

function createReportMessage(chatContainer, content, sourcesCount, websitesVisited) {
    // This function is kept for backwards compatibility
    // but normally won't be called as reports use result_preview now

    // Mark research as complete
    if (researchContainer) {
        const header = researchContainer.querySelector('.research-title');
        if (header) {
            header.textContent = `Research complete - ${sourcesCount} sources`;
        }
    }

    // Reset for next research
    resetResearchState();
}

function resetResearchState() {
    // Reset all research state for next research session
    console.log('[research-ui] resetResearchState called, clearing', currentQueries.length, 'queries and', Object.keys(queryData).length, 'query data entries');
    researchContainer = null;
    queryData = {};
    currentQueries = [];
    showIrrelevant = false;
}
