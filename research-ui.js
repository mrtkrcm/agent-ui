// Research UI helper functions

function createStatusMessage(chatContainer, message, iteration, totalIterations) {
    const statusDiv = document.createElement('div');
    statusDiv.className = 'research-status';

    let progressInfo = '';
    if (iteration !== undefined && totalIterations !== undefined) {
        progressInfo = `<span class="iteration-badge">Iteration ${iteration}/${totalIterations}</span>`;
    }

    statusDiv.innerHTML = `
        <div class="status-icon">🔍</div>
        <div class="status-message">${escapeHtml(message)}</div>
        ${progressInfo}
    `;
    chatContainer.appendChild(statusDiv);
}

function createQueriesMessage(chatContainer, queries, iteration) {
    const queriesDiv = document.createElement('div');
    queriesDiv.className = 'research-queries';
    queriesDiv.innerHTML = `
        <div class="queries-label">Search Queries (Iteration ${iteration})</div>
        <ul class="queries-list">
            ${queries.map(q => `<li>${escapeHtml(q)}</li>`).join('')}
        </ul>
    `;
    chatContainer.appendChild(queriesDiv);
}

function updateProgress(chatContainer, message, websitesVisited, maxWebsites) {
    // Find or create progress indicator
    let progressDiv = chatContainer.querySelector('.research-progress');

    if (!progressDiv) {
        progressDiv = document.createElement('div');
        progressDiv.className = 'research-progress';
        chatContainer.appendChild(progressDiv);
    }

    let progressBar = '';
    if (websitesVisited !== undefined && maxWebsites !== undefined) {
        const percent = Math.min(100, (websitesVisited / maxWebsites) * 100);
        progressBar = `
            <div class="progress-bar">
                <div class="progress-fill" style="width: ${percent}%"></div>
            </div>
            <div class="progress-count">${websitesVisited}/${maxWebsites} websites</div>
        `;
    }

    progressDiv.innerHTML = `
        <div class="progress-message">${escapeHtml(message)}</div>
        ${progressBar}
    `;
}

function createSourceMessage(chatContainer, title, url, analysis, findingCount) {
    const sourceDiv = document.createElement('div');
    sourceDiv.className = 'research-source';
    sourceDiv.innerHTML = `
        <div class="source-header">
            <span class="source-badge">Source #${findingCount}</span>
            <a href="${escapeHtml(url)}" target="_blank" class="source-url">${escapeHtml(title)}</a>
        </div>
        <div class="source-analysis">${escapeHtml(analysis)}</div>
    `;
    chatContainer.appendChild(sourceDiv);
}

function createAssessmentMessage(chatContainer, sufficient, missingAspects, findingsCount) {
    const assessmentDiv = document.createElement('div');
    assessmentDiv.className = 'research-assessment';

    const status = sufficient ? '✅ Research Complete' : '🔄 Continuing Research';
    const statusClass = sufficient ? 'complete' : 'continuing';

    let missingHtml = '';
    if (missingAspects && missingAspects.length > 0) {
        missingHtml = `
            <div class="missing-aspects">
                <strong>Missing aspects:</strong>
                <ul>${missingAspects.map(a => `<li>${escapeHtml(a)}</li>`).join('')}</ul>
            </div>
        `;
    }

    assessmentDiv.innerHTML = `
        <div class="assessment-status ${statusClass}">${status}</div>
        <div class="assessment-info">Gathered ${findingsCount} relevant sources</div>
        ${missingHtml}
    `;
    chatContainer.appendChild(assessmentDiv);
}

function createReportMessage(chatContainer, content, sourcesCount, websitesVisited) {
    const reportDiv = document.createElement('div');
    reportDiv.className = 'research-report';
    reportDiv.innerHTML = `
        <div class="report-header">
            <div class="report-title">📊 Research Report</div>
            <div class="report-stats">${sourcesCount} sources • ${websitesVisited} websites analyzed</div>
        </div>
        <div class="report-content">${parseMarkdown(content)}</div>
    `;
    chatContainer.appendChild(reportDiv);
}
