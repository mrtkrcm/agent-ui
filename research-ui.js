// Research UI - Grouped by queries with stats and toggle

let researchContainer = null;
let currentQueries = [];
let queryData = {};  // query_index -> {sources: [], stats: {}}
let showIrrelevant = false;  // Toggle state

function getOrCreateResearchContainer(chatContainer) {
    if (!researchContainer || !chatContainer.contains(researchContainer)) {
        researchContainer = document.createElement('div');
        researchContainer.className = 'research-container';
        researchContainer.innerHTML = `
            <div class="research-header">
                <div class="research-title">Research in progress...</div>
                <button class="toggle-irrelevant-btn" onclick="toggleIrrelevantSources()">
                    Show irrelevant sources
                </button>
            </div>
            <div class="research-body">
                <div class="research-queries-section"></div>
            </div>
        `;
        chatContainer.appendChild(researchContainer);
    }
    return researchContainer;
}

function createStatusMessage(chatContainer, message) {
    const container = getOrCreateResearchContainer(chatContainer);
    const header = container.querySelector('.research-title');
    header.textContent = message;
}

function createQueriesMessage(chatContainer, queries, iteration) {
    currentQueries = queries;
    queryData = {};  // Reset

    // Initialize query data
    queries.forEach((query, idx) => {
        queryData[idx] = {
            query: query,
            sources: [],
            stats: { relevant: 0, irrelevant: 0, error: 0 }
        };
    });

    const container = getOrCreateResearchContainer(chatContainer);
    const queriesSection = container.querySelector('.research-queries-section');

    // Create query sections
    let html = '<div class="queries-title">Search queries:</div>';
    queries.forEach((query, idx) => {
        html += `
            <div class="query-group" id="query-group-${idx}">
                <div class="query-header" style="cursor: pointer;" onclick="document.getElementById('query-sources-${idx}').scrollIntoView({behavior: 'smooth', block: 'nearest'})">
                    <span class="query-text">${escapeHtml(query)}</span>
                    <span class="query-stats" id="query-stats-${idx}">0 relevant / 0 not relevant / 0 failed</span>
                </div>
                <div class="query-sources" id="query-sources-${idx}"></div>
            </div>
        `;
    });

    queriesSection.innerHTML = html;
}

function createSourceMessage(chatContainer, data) {
    // data includes: query_index, query_text, title, url, analysis, is_relevant, is_error, error_message

    const queryIdx = data.query_index;

    // Store source data
    if (!queryData[queryIdx]) {
        queryData[queryIdx] = {
            query: data.query_text,
            sources: [],
            stats: { relevant: 0, irrelevant: 0, error: 0 }
        };
    }

    queryData[queryIdx].sources.push(data);

    // Update display if relevant or if showing irrelevant
    if (data.is_relevant || showIrrelevant) {
        renderQuerySources(queryIdx);
    }
}

function updateQueryStats(queryIdx, stats) {
    // Update stored stats
    if (queryData[queryIdx]) {
        queryData[queryIdx].stats = stats;
    }

    // Update stats display
    const statsEl = document.getElementById(`query-stats-${queryIdx}`);
    if (statsEl) {
        const parts = [];
        if (stats.relevant > 0) parts.push(`${stats.relevant} relevant`);
        if (stats.irrelevant > 0) parts.push(`${stats.irrelevant} not relevant`);
        if (stats.error > 0) parts.push(`${stats.error} failed`);

        statsEl.textContent = parts.length > 0 ? parts.join(' / ') : 'No results yet';
        statsEl.style.color = stats.relevant > 0 ? '#2e7d32' : '#666';
    }
}

function renderQuerySources(queryIdx) {
    const sourcesContainer = document.getElementById(`query-sources-${queryIdx}`);
    if (!sourcesContainer || !queryData[queryIdx]) return;

    const sources = queryData[queryIdx].sources;

    // Filter sources based on toggle
    const visibleSources = showIrrelevant ? sources : sources.filter(s => s.is_relevant);

    if (visibleSources.length === 0) {
        sourcesContainer.innerHTML = '<div class="no-sources">No sources to display</div>';
        return;
    }

    let html = '';
    visibleSources.forEach((source, idx) => {
        const sourceId = `source-${queryIdx}-${idx}`;
        const statusClass = source.is_error ? 'error' : (source.is_relevant ? 'relevant' : 'irrelevant');

        html += `
            <div class="research-source ${statusClass}">
                <div class="source-header" onclick="toggleSourceContent('${sourceId}')">
                    <span class="source-status-icon">${source.is_error ? '✗' : (source.is_relevant ? '✓' : '○')}</span>
                    <a href="${escapeHtml(source.url)}" target="_blank" class="source-url" onclick="event.stopPropagation()">${escapeHtml(source.title)}</a>
                    <span class="source-toggle">▼</span>
                </div>
                <div class="source-analysis" id="${sourceId}" style="display: none;">
                    ${parseMarkdown(source.analysis)}
                </div>
            </div>
        `;
    });

    sourcesContainer.innerHTML = html;
}

function toggleSourceContent(sourceId) {
    const content = document.getElementById(sourceId);
    if (!content) return;

    const header = content.previousElementSibling;
    const toggle = header.querySelector('.source-toggle');

    if (content.style.display === 'none') {
        content.style.display = 'block';
        toggle.textContent = '▲';
    } else {
        content.style.display = 'none';
        toggle.textContent = '▼';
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

function createAssessmentMessage(chatContainer, sufficient, missingAspects, findingsCount) {
    const container = getOrCreateResearchContainer(chatContainer);
    const header = container.querySelector('.research-title');

    if (sufficient) {
        header.textContent = `Research complete - ${findingsCount} relevant sources found`;
    } else {
        header.textContent = `Continuing research - ${findingsCount} relevant sources found so far`;
    }
}

function createReportMessage(chatContainer, content, sourcesCount, websitesVisited) {
    // This function is kept for backwards compatibility
    // but normally won't be called as reports use result_preview now

    // Mark research as complete
    if (researchContainer) {
        const header = researchContainer.querySelector('.research-title');
        header.textContent = `Research complete - ${sourcesCount} sources`;
    }

    // Reset for next research
    researchContainer = null;
    queryData = {};
    currentQueries = [];
    showIrrelevant = false;
}
