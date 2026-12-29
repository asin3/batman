async function fetchAPI(endpoint, options = {}) {
    const response = await fetch(endpoint, options);
    if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `${endpoint}: HTTP ${response.status}`);
    }
    return response.json();
}

function showMessage(elementId, message, status = "success") {
    const element = document.getElementById(elementId);
    element.textContent = message;
    element.className = `status-message status-${status}`;
}

let pendingDocuments = [];
let selectedAcademicContext = null;
const selectedDocumentIds = new Set();
let lastPreviewedDocumentIds = null;

function invalidatePreview() {
    lastPreviewedDocumentIds = null;
    const button = document.getElementById("execute-selected-button");
    if (button) button.disabled = true;
    const results = document.getElementById("preview-results");
    if (results) results.replaceChildren();
}

function updateSelectionCount() {
    document.getElementById("selection-count").textContent =
        `${selectedDocumentIds.size} documents selected`;
}

function renderPendingDocuments() {
    const container = document.getElementById("pending-documents-content");
    container.replaceChildren();

    const toolbar = document.createElement("div");
    toolbar.className = "action-row";

    const selectAll = document.createElement("button");
    selectAll.textContent = "Select All";
    selectAll.onclick = () => {
        pendingDocuments.forEach(record =>
            selectedDocumentIds.add(record.document_id)
        );
        invalidatePreview();
        renderPendingDocuments();
    };

    const clearSelection = document.createElement("button");
    clearSelection.textContent = "Clear Selection";
    clearSelection.onclick = () => {
        selectedDocumentIds.clear();
        invalidatePreview();
        renderPendingDocuments();
    };

    toolbar.append(selectAll, clearSelection);
    container.appendChild(toolbar);

    const count = document.createElement("p");
    count.id = "selection-count";
    container.appendChild(count);

    const list = document.createElement("div");
    list.className = "document-list";

    pendingDocuments.forEach(record => {
        const item = document.createElement("div");
        item.className = "document-list-item";

        const checkbox = document.createElement("input");
        checkbox.type = "checkbox";
        checkbox.checked = selectedDocumentIds.has(record.document_id);

        checkbox.onchange = () => {
            if (checkbox.checked) {
                selectedDocumentIds.add(record.document_id);
            } else {
                selectedDocumentIds.delete(record.document_id);
            }
            invalidatePreview();
            updateSelectionCount();
        };

        const label = document.createElement("label");
        label.className = "document-label";

        const filename = document.createElement("span");
        filename.textContent = record.file;

        const status = document.createElement("span");
        status.className = "document-status";
        status.textContent = record.status;

        label.append(checkbox, filename, status);
        item.appendChild(label);
        list.appendChild(item);
    });

    container.appendChild(list);
    updateSelectionCount();
}

async function previewSelectedDocuments() {
    const resultPanel = document.getElementById("preview-results");

    if (selectedDocumentIds.size === 0) {
        showMessage("preview-results", "Select at least one document.", "error");
        return;
    }

    invalidatePreview();
    resultPanel.textContent = "Preparing read-only preview...";

    try {
        const result = await fetchAPI("/api/ram-baan/preview", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                selected_document_ids: [...selectedDocumentIds]
            })
        });

        resultPanel.replaceChildren();

        const heading = document.createElement("p");
        heading.textContent =
            `Preview complete: ${result.selected_total} documents.`;
        resultPanel.appendChild(heading);

        const list = document.createElement("div");
        list.className = "preview-list";

        result.documents.forEach(record => {
            const item = document.createElement("div");
            item.className = "preview-list-item";
            item.textContent = `${record.status}: ${record.action}`;
            list.appendChild(item);
        });

        resultPanel.appendChild(list);
        lastPreviewedDocumentIds = [...selectedDocumentIds].sort();
        const executeButton = document.getElementById("execute-selected-button");
        if (executeButton) executeButton.disabled = false;

    } catch (error) {
        showMessage(
            "preview-results",
            `Preview failed: ${error.message}`,
            "error"
        );
    }
}

async function resetSelectedDocuments() {
    const currentIds = [...selectedDocumentIds].sort();

    if (currentIds.length === 0) {
        showMessage("preview-results", "Select at least one document to reset.", "error");
        return;
    }

    const confirmed = window.confirm(
        `RESET ${currentIds.length} selected document(s)?\\n\\n` +
        "Generated processing artifacts and vector records will be cleared. " +
        "Original PDFs and Document IDs will be preserved. " +
        "Documents will return to RAW for fresh processing."
    );
    if (!confirmed) return;

    const button = document.getElementById("reset-selected-button");
    button.disabled = true;
    showMessage("preview-results", "Document Reset started...", "warning");

    try {
        const result = await fetchAPI("/api/documents/reset", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                selected_document_ids: currentIds,
                confirm: true
            })
        });

        const panel = document.getElementById("preview-results");
        const summary = document.createElement("p");
        summary.textContent =
            `Reset finished. Reset: ${result.reset_count}; Failed: ${result.failed_count}.`;
        panel.replaceChildren(summary);

        result.results.forEach(item => {
            const line = document.createElement("p");
            line.textContent = item.status === "FAILED"
                ? `${item.document_id}: FAILED — ${item.error}`
                : `${item.document_id}: reset to RAW; vectors deleted: ${item.deleted_vector_records}.`;
            panel.appendChild(line);
        });

        lastPreviewedDocumentIds = null;
    } catch (error) {
        showMessage("preview-results", `Reset failed: ${error.message}`, "error");
    } finally {
        button.disabled = false;
    }
}

async function resumeSelectedDocuments() {
    const currentIds = [...selectedDocumentIds].sort();

    if (currentIds.length === 0) {
        showMessage("preview-results", "Select at least one interrupted RapidOCR document.", "error");
        return;
    }

    const confirmed = window.confirm(
        `Resume ${currentIds.length} selected interrupted RapidOCR document(s)?`
    );
    if (!confirmed) return;

    const button = document.getElementById("resume-selected-button");
    button.disabled = true;
    showMessage("preview-results", "RapidOCR resume started...", "warning");

    try {
        const result = await fetchAPI("/api/ram-baan/resume", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ selected_document_ids: currentIds })
        });

        const summary = document.createElement("p");
        summary.textContent =
            `Resume finished. Status: ${result.overall_status}. Selected: ${result.selected}.`;
        document.getElementById("preview-results").replaceChildren(summary);
        lastPreviewedDocumentIds = null;
    } catch (error) {
        showMessage("preview-results", `Resume failed: ${error.message}`, "error");
    } finally {
        button.disabled = false;
    }
}


async function executeSelectedDocuments() {
    const currentIds = [...selectedDocumentIds].sort();

    if (
        !lastPreviewedDocumentIds ||
        JSON.stringify(currentIds) !== JSON.stringify(lastPreviewedDocumentIds) ||
        currentIds.length === 0
    ) {
        invalidatePreview();
        showMessage("preview-results", "Selection changed. Run Preview Selected again.", "error");
        return;
    }

    const confirmed = window.confirm(
        `You are about to execute Ram Baan for ${currentIds.length} selected document(s).\\n\\nThis will start actual ingestion using the configured pipeline. Continue?`
    );

    if (!confirmed) return;

    const button = document.getElementById("execute-selected-button");
    button.disabled = true;
    showMessage("preview-results", "Ram Baan execution started...", "success");

    try {
        const result = await fetchAPI("/api/ram-baan/run", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ selected_document_ids: currentIds })
        });

        lastPreviewedDocumentIds = null;
        const summary = document.createElement("p");
        summary.textContent =
            `Execution finished. Status: ${result.overall_status || "Completed"}. Selected: ${result.selected ?? currentIds.length}. Failed: ${result.failed ?? "See report"}.`;
        document.getElementById("preview-results").replaceChildren(summary);
    } catch (error) {
        showMessage("preview-results", `Execution request failed: ${error.message}`, "error");
    }
}


function renderFolderManagement(taxonomy) {
    const container = document.getElementById("folder-management-content");
    container.replaceChildren();

    const educationTypes = taxonomy.education_types || {};
    const typeSelect = document.createElement("select");
    typeSelect.id = "blic-education-type";
    typeSelect.required = true;

    function addOptions(select, values, emptyLabel = "Select...") {
        select.replaceChildren();
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = emptyLabel;
        select.appendChild(placeholder);

        values.forEach(item => {
            const option = document.createElement("option");
            option.value = item.value ?? item;
            option.textContent = item.label ?? item;
            select.appendChild(option);
        });
    }

    function addField(id, labelText, control) {
        const group = document.createElement("div");
        group.className = "form-group";
        const label = document.createElement("label");
        label.htmlFor = id;
        label.textContent = labelText;
        group.append(label, control);
        container.appendChild(group);
    }

    addOptions(
        typeSelect,
        Object.entries(educationTypes).map(([key, details]) => ({
            value: key,
            label: details.label
        }))
    );
    addField("blic-education-type", "Education Type", typeSelect);

    const dynamicFields = document.createElement("div");
    dynamicFields.id = "blic-dynamic-academic-fields";
    container.appendChild(dynamicFields);

    const categorySelect = document.createElement("select");
    categorySelect.id = "blic-category";
    categorySelect.required = true;
    addOptions(categorySelect, taxonomy.source_categories || []);
    addField("blic-category", "Source Category", categorySelect);

    function renderSelectedType() {
        dynamicFields.replaceChildren();
        selectedAcademicContext = null;

        const typeKey = typeSelect.value;
        const type = educationTypes[typeKey];
        if (!type) return;

        const authoritySelect = document.createElement("select");
        authoritySelect.id = "blic-authority";
        authoritySelect.required = true;

        const authorities = type.authorities || {};
        addOptions(
            authoritySelect,
            Object.entries(authorities).map(([key, details]) => ({
                value: key,
                label: details.label || key
            })),
            Object.keys(authorities).length
                ? "Select..."
                : "No authorities configured yet"
        );
        authoritySelect.disabled = Object.keys(authorities).length === 0;

        const authorityLabel = type.authority_label || "Authority";
        const authorityGroup = document.createElement("div");
        authorityGroup.className = "form-group";
        const label = document.createElement("label");
        label.htmlFor = "blic-authority";
        label.textContent = authorityLabel;
        authorityGroup.append(label, authoritySelect);
        dynamicFields.appendChild(authorityGroup);

        const hierarchyContainer = document.createElement("div");
        hierarchyContainer.id = "blic-hierarchy-fields";
        dynamicFields.appendChild(hierarchyContainer);

        function renderHierarchy() {
            hierarchyContainer.replaceChildren();
            const authority = authorities[authoritySelect.value];

            if (!authority) {
                selectedAcademicContext = null;
                return;
            }

            const selections = {};
            const controls = [];
            const labels = {
                class: "Class",
                course_stream: "Course / Stream",
                year_semester: "Year / Semester",
                subject: "Subject",
                qualification: "Qualification",
                exam: "Exam"
            };

            (type.hierarchy || []).forEach(dimension => {
                const select = document.createElement("select");
                select.id = `blic-dimension-${dimension}`;
                select.required = true;

                let values = authority[dimension] || [];
                if (dimension === "class") values = authority.classes || [];
                if (dimension === "subject") values = authority.subjects || [];

                addOptions(select, values);
                select.disabled = values.length === 0;

                const group = document.createElement("div");
                group.className = "form-group";
                const fieldLabel = document.createElement("label");
                fieldLabel.htmlFor = select.id;
                fieldLabel.textContent = labels[dimension] ||
                    dimension.replaceAll("_", " ").replace(/\b\w/g, c => c.toUpperCase());
                group.append(fieldLabel, select);
                hierarchyContainer.appendChild(group);
                controls.push({ dimension, select });
            });

            function updateContext() {
                controls.forEach(({ dimension, select }) => {
                    selections[dimension] = select.value;
                });

                selectedAcademicContext = {
                    education_type: typeKey,
                    authority: authoritySelect.value,
                    selections: { ...selections },
                    category: categorySelect.value
                };
            }

            controls.forEach(({ select }) => {
                select.addEventListener("change", updateContext);
            });
            categorySelect.addEventListener("change", updateContext);
            updateContext();
        }

        authoritySelect.addEventListener("change", renderHierarchy);
        renderHierarchy();
    }

    typeSelect.addEventListener("change", renderSelectedType);
    categorySelect.addEventListener("change", () => {
        if (selectedAcademicContext) {
            selectedAcademicContext.category = categorySelect.value;
        }
    });
}

function renderPDFUpload() {
    const container = document.getElementById("pdf-upload-content");
    container.replaceChildren();

    const group = document.createElement("div");
    group.className = "form-group";

    const label = document.createElement("label");
    label.htmlFor = "blic-pdf-files";
    label.textContent = "Select PDF files";

    const input = document.createElement("input");
    input.id = "blic-pdf-files";
    input.type = "file";
    input.accept = ".pdf,application/pdf";
    input.multiple = true;

    const selectedFiles = document.createElement("p");
    selectedFiles.id = "blic-upload-selection";
    selectedFiles.className = "status-message";
    selectedFiles.textContent = "No files selected.";

    input.addEventListener("change", () => {
        const files = [...input.files];
        selectedFiles.textContent = files.length
            ? `${files.length} file(s) selected: ${files.map(file => file.name).join(", ")}`
            : "No files selected.";
    });

    group.append(label, input, selectedFiles);

    const uploadButton = document.createElement("button");
    uploadButton.id = "blic-upload-button";
    uploadButton.textContent = "Upload PDFs";

    const result = document.createElement("div");
    result.id = "blic-upload-result";
    result.className = "status-message";

    container.append(group, uploadButton, result);

    uploadButton.onclick = async () => {
        result.replaceChildren();
        result.className = "status-message";

        const files = [...input.files];

        if (!files.length) {
            showMessage("blic-upload-result", "Select at least one PDF.", "error");
            return;
        }

        const context = selectedAcademicContext;
        if (
            !context ||
            context.education_type !== "school" ||
            !context.authority ||
            !context.selections.class ||
            !context.selections.subject ||
            !context.category
        ) {
            showMessage(
                "blic-upload-result",
                "Complete a configured School hierarchy first. Other Education Types will be enabled when their taxonomy options are configured.",
                "error"
            );
            return;
        }

        const selection = {
            board: context.authority,
            grade: context.selections.class,
            subject: context.selections.subject,
            category: context.category
        };

        const invalidFiles = files.filter(
            file => !file.name.toLowerCase().endsWith(".pdf")
        );

        if (invalidFiles.length) {
            showMessage(
                "blic-upload-result",
                "Only PDF files are accepted.",
                "error"
            );
            return;
        }

        const formData = new FormData();
        formData.append("board", selection.board);
        formData.append("grade", selection.grade);
        formData.append("subject", selection.subject);
        formData.append("category", selection.category);

        files.forEach(file => formData.append("files", file));

        uploadButton.disabled = true;
        showMessage("blic-upload-result", "Uploading PDFs...", "warning");

        try {
            const response = await fetchAPI("/api/documents/upload", {
                method: "POST",
                body: formData
            });

            result.replaceChildren();

            const heading = document.createElement("p");
            heading.textContent =
                `Upload successful: ${response.uploaded_count} PDF(s) registered.`;
            result.appendChild(heading);

            const registrationList = document.createElement("div");
            registrationList.className = "preview-list";

            (response.documents || []).forEach(record => {
                const item = document.createElement("div");
                item.className = "preview-list-item";
                item.textContent =
                    `${record.document_id} — ${record.file} — ${record.status}`;
                registrationList.appendChild(item);
            });

            result.appendChild(registrationList);
            result.className = "status-message status-success";

            input.value = "";
            selectedFiles.textContent = "No files selected.";

            try {
                const pending = await fetchAPI("/api/documents/pending");
                pendingDocuments = pending.documents || [];
                selectedDocumentIds.clear();
                invalidatePreview();
                renderPendingDocuments();
            } catch (refreshError) {
                const warning = document.createElement("p");
                warning.textContent =
                    `Registration succeeded, but pending documents could not refresh: ${refreshError.message}`;
                warning.className = "status-message status-warning";
                result.appendChild(warning);
            }
        } catch (error) {
            showMessage(
                "blic-upload-result",
                `Upload failed: ${error.message}`,
                "error"
            );
        } finally {
            uploadButton.disabled = false;
        }
    };
}

async function initializeBLIC() {
    const connection = document.getElementById("connection-status");
    renderPDFUpload();

    try {
        const health = await fetchAPI("/api/health");
        const stamp = document.getElementById("environment-stamp");
        const environment = String(health.environment || "").toUpperCase();
        stamp.textContent = environment;
        stamp.className = `environment-stamp ${environment.toLowerCase()}`;
        connection.textContent = `${health.service}: Connected`;
        connection.style.color = "#8ee0ad";
    } catch (error) {
        connection.textContent = "Backend disconnected";
        connection.style.color = "#ff9999";
        console.error(error);
        return;
    }

    try {
        const taxonomy = await fetchAPI("/api/taxonomy");
        renderFolderManagement(taxonomy);
        console.log("BLIC taxonomy selectors populated.");
    } catch (error) {
        showMessage(
            "folder-management-content",
            `Taxonomy loading failed: ${error.message}`,
            "error"
        );
    }

    try {
        const result = await fetchAPI("/api/documents/pending");
        pendingDocuments = result.documents;
        selectedDocumentIds.clear();

        const previewButton = document.createElement("button");
        previewButton.textContent = "Preview Selected";
        previewButton.onclick = previewSelectedDocuments;

        const executeButton = document.createElement("button");
        executeButton.id = "execute-selected-button";
        executeButton.textContent = "Execute Selected";
        executeButton.disabled = true;
        executeButton.onclick = executeSelectedDocuments;

        const panel = document.getElementById("ram-baan-content");
        const results = document.createElement("div");
        results.id = "preview-results";
        const resumeButton = document.createElement("button");
        resumeButton.id = "resume-selected-button";
        resumeButton.textContent = "Resume Selected (RapidOCR)";
        resumeButton.onclick = resumeSelectedDocuments;

        const resetButton = document.createElement("button");
        resetButton.id = "reset-selected-button";
        resetButton.textContent = "Reset Selected";
        resetButton.onclick = resetSelectedDocuments;

        panel.replaceChildren(previewButton, resumeButton, resetButton, executeButton, results);

        renderPendingDocuments();
    } catch (error) {
        showMessage(
            "pending-documents-content",
            `Pending documents loading failed: ${error.message}`,
            "error"
        );
    }
}



let ramBaanStartedAt = null;
let ramBaanElapsedTimer = null;

function formatElapsed(seconds) {
    const value = Math.max(0, Math.floor(Number(seconds) || 0));
    return `${Math.floor(value / 60)}m ${value % 60}s`;
}

function normaliseRamBaanStatus(event) {
    const raw = String(event.status || event.state || "").toLowerCase();

    if (["failed", "document_failed"].includes(raw)) return "Failed";
    if (["timeout", "timed_out"].includes(raw)) return "Timed Out";
    if (["interrupted", "worker_interrupted"].includes(raw)) return "Interrupted";

    if (raw === "document_completed") {
        const outcome = String(event.outcome || event.overall_status || "").toUpperCase();
        return outcome.includes("ERROR") ? "Failed" : "Completed";
    }

    if (raw === "completed") {
        const outcome = String(event.overall_status || "").toUpperCase();
        return outcome.includes("ERROR") ? "Failed" : "Completed";
    }

    if (["started", "running", "document_started", "completed_and_saved",
         "already_completed"].includes(raw)) return "Running";

    if (event.stage === "ocr" || event.stage === "embedding" ||
        event.stage === "indexing") return "Running";

    return raw ? raw.replaceAll("_", " ") : "Waiting";
}

function updateRamBaanProgress(event) {
    const state = document.getElementById("ram-baan-state");
    const documentNode = document.getElementById("ram-baan-document");
    const pageNode = document.getElementById("ram-baan-page");
    const elapsedNode = document.getElementById("ram-baan-elapsed");
    const fill = document.getElementById("ram-baan-page-fill");
    const recovery = document.getElementById("ram-baan-recovery");

    if (!state || !documentNode || !pageNode || !elapsedNode || !fill) return;

    const status = normaliseRamBaanStatus(event);
    state.textContent = status;
    state.className = `ram-baan-state status-${status.toLowerCase().replaceAll(" ", "-")}`;

    if (event.document_id) documentNode.textContent = event.document_id;

    if (event.current_page != null && event.total_pages != null) {
        const current = Number(event.current_page) || 0;
        const total = Number(event.total_pages) || 0;
        pageNode.textContent = total > 0 ? `${current} / ${total}` : "—";
        fill.style.width = total > 0
            ? `${Math.max(0, Math.min(100, current / total * 100))}%`
            : "0%";
    } else if (status === "Completed") {
        pageNode.textContent = "Completed";
        fill.style.width = "100%";
    }

    if (event.elapsed_seconds != null) {
        elapsedNode.textContent = formatElapsed(event.elapsed_seconds);
    } else if (status === "Running") {
        if (!ramBaanStartedAt) {
            ramBaanStartedAt = Date.now();
            if (ramBaanElapsedTimer) clearInterval(ramBaanElapsedTimer);
            ramBaanElapsedTimer = setInterval(() => {
                if (ramBaanStartedAt) {
                    elapsedNode.textContent =
                        formatElapsed((Date.now() - ramBaanStartedAt) / 1000);
                }
            }, 1000);
        }
    }

    if (["Completed", "Failed", "Timed Out", "Interrupted"].includes(status)) {
        if (ramBaanElapsedTimer) clearInterval(ramBaanElapsedTimer);
        ramBaanElapsedTimer = null;
        if (event.elapsed_seconds == null && ramBaanStartedAt) {
            elapsedNode.textContent =
                formatElapsed((Date.now() - ramBaanStartedAt) / 1000);
        }
        ramBaanStartedAt = null;
    }

    if (recovery) {
        let recoveryNode = recovery.querySelector(".recovery-details");
        let errorNode = recovery.querySelector(".recovery-error");

        if (!recoveryNode || !errorNode) {
            recovery.replaceChildren();
            recoveryNode = document.createElement("div");
            recoveryNode.className = "recovery-details";
            errorNode = document.createElement("div");
            errorNode.className = "recovery-error";
            recovery.append(recoveryNode, errorNode);
        }

        if (event.checkpoint_available !== undefined ||
            event.recovery_eligible !== undefined) {
            recoveryNode.textContent =
                `Checkpoint: ${event.checkpoint_available ? "Available" : "Not available"}; ` +
                `Recovery: ${event.recovery_eligible ? "Eligible" : "Not eligible"}`;
        }

        const errorText = event.error || event.reason || event.detail || event.message;
        if (errorText) {
            errorNode.textContent = `Execution detail: ${errorText}`;
        }
    }
}

function connectProgressStream() {
    const container = document.getElementById("pipeline-progress-content");
    if (!container) return;

    container.replaceChildren();

    const connection = document.createElement("p");
    connection.textContent = "Connecting to live progress...";
    container.appendChild(connection);

    const eventList = document.createElement("div");
    eventList.className = "progress-event-list";
    container.appendChild(eventList);

    const stream = new EventSource("/api/progress/events");

    stream.onopen = () => {
        connection.textContent = "Live progress: Connected";
    };

    stream.onmessage = (message) => {
        try {
            const progressEvent = JSON.parse(message.data);
            updateRamBaanProgress(progressEvent);
        } catch (_) {
            // Existing event rendering below remains responsible for its own parsing.
        }

        try {
            const event = JSON.parse(message.data);
            const item = document.createElement("div");
            item.className = "progress-event";

            const stage = event.stage || "Pipeline";
            const status = event.status || "";
            const details = [];

            if (event.document_id) details.push(event.document_id);

            if (event.stage === "ocr" && event.current_page != null) {
                details.push(
                    `Page ${event.current_page}/${event.total_pages || "?"}`
                );
                if (event.text_blocks != null) {
                    details.push(`${event.text_blocks} text blocks`);
                }
            }

            if (event.engine) details.push(event.engine);
            if (event.registered != null) {
                details.push(`${event.registered} registered`);
            }
            if (event.selected != null) {
                details.push(`${event.selected} selected`);
            }
            if (event.chunked != null) {
                details.push(`${event.chunked} chunked`);
            }
            if (event.chunks != null) {
                details.push(`${event.chunks} chunks`);
            }
            if (event.documents != null) {
                details.push(`${event.documents} documents`);
            }
            if (event.documents_indexed != null) {
                details.push(`${event.documents_indexed} indexed`);
            }
            if (event.chunks_indexed != null) {
                details.push(`${event.chunks_indexed} chunks indexed`);
            }
            if (event.failed != null && event.failed !== 0) {
                details.push(`${event.failed} failed`);
            }
            if (event.skipped != null && event.skipped !== 0) {
                details.push(`${event.skipped} skipped`);
            }
            if (event.reason) details.push(event.reason);
            if (event.error) details.push(event.error);
            if (event.detail || event.message) {
                details.push(event.detail || event.message);
            }

            item.textContent = [stage, status, ...details]
                .filter(Boolean)
                .join(" — ");

            eventList.prepend(item);
        } catch (error) {
            console.error("Invalid progress event:", error);
        }
    };

    stream.onerror = () => {
        connection.textContent = "Live progress: Reconnecting...";
    };
}

document.addEventListener("DOMContentLoaded", () => {
    initializeBLIC();
    connectProgressStream();
    loadDocumentLibrary();
});


async function processDocumentVersion(documentId, versionId) {
    if (!confirm(`Process ${documentId} version ${versionId} using RapidOCR?`)) {
        return;
    }

    try {
        const response = await fetch(
            `/api/documents/${encodeURIComponent(documentId)}/versions/${encodeURIComponent(versionId)}/process`,
            { method: "POST" }
        );
        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.error || `HTTP ${response.status}`);
        }

        alert(`Processing completed for ${documentId} ${versionId}.`);
        await loadDocumentLibrary();
    } catch (error) {
        alert(`Version processing failed: ${error.message}`);
    }
}

function libraryEscape(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;",
        '"': "&quot;", "'": "&#39;"
    })[char]);
}

async function loadDocumentLibrary() {
    const container = document.getElementById("document-library-content");
    if (!container) return;
    try {
        const response = await fetch("/api/documents/library");
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || `HTTP ${response.status}`);
        }
        renderDocumentLibrary(result.documents || []);
    } catch (error) {
        container.textContent = `Unable to load Document Library: ${error.message}`;
    }
}

function renderDocumentLibrary(documents) {
    const container = document.getElementById("document-library-content");
    if (!container) return;

    if (!documents.length) {
        container.innerHTML = "<p>No registered documents found.</p>";
        return;
    }

    const rows = documents.map(document => {
        const id = libraryEscape(document.document_id);
        const status = libraryEscape(document.status || "UNKNOWN");
        const active = libraryEscape(document.active_version_id || "V001");
        let versions = document.versions || [];
        if (!Array.isArray(versions)) versions = Object.values(versions);

        const history = versions.map(version => {
            const versionId = libraryEscape(version.version_id);
            const versionStatus = libraryEscape(version.status || "UNKNOWN");
            const candidate = version.version_id !== "V001";
            const canProcess = candidate &&
                ["RAW", "FAILED"].includes(String(version.status || "").toUpperCase());

            return `<div class="document-version">
                <span>${versionId} — ${versionStatus}</span>
                ${canProcess ? `<button type="button"
                    onclick="processDocumentVersion('${id}', '${versionId}')">
                    Process Version</button>` : ""}
                ${String(version.status || "").toUpperCase() === "INDEXED" && version.version_id === document.active_version_id
                    ? "<strong>Active</strong>" : ""}
                ${String(version.status || "").toUpperCase() === "INDEXED" && version.version_id !== document.active_version_id
                    ? `<button type="button" onclick="activateLibraryVersion('${id}', '${versionId}')">Approve &amp; Activate</button>
                       <button type="button" onclick="rollbackLibraryVersion('${id}', '${versionId}')">Rollback / Reactivate</button>` : ""}
            </div>`;
        }).join("");

        return `<div class="document-library-item">
            <label>
                <input type="checkbox" class="library-document-checkbox"
                    value="${id}" onchange="updateLibrarySelectionCount()">
                <strong>${id}</strong>
            </label>
            <p>Lifecycle: ${status} | Active version: ${active}</p>
            <div class="document-replace-action">
                <input type="file" accept=".pdf,application/pdf"
                    id="replace-file-${id}" style="display:none"
                    onchange="uploadReplacement('${id}', this)">
                <button type="button"
                    onclick="document.getElementById('replace-file-${id}').click()">
                    Replace Document
                </button>
            </div>
            <div class="document-version-history">
                ${history || "<p>No version history available.</p>"}
            </div>
        </div>`;
    }).join("");

    container.innerHTML = `
        <div class="library-selection-controls">
            <button type="button" onclick="selectAllLibraryDocuments()">Select All</button>
            <button type="button" onclick="clearLibrarySelection()">Clear Selection</button>
            <span id="library-selection-count">0 documents selected</span>
        </div>
        ${rows}`;
}

function selectAllLibraryDocuments() {
    document.querySelectorAll(".library-document-checkbox")
        .forEach(checkbox => checkbox.checked = true);
    updateLibrarySelectionCount();
}

function clearLibrarySelection() {
    document.querySelectorAll(".library-document-checkbox")
        .forEach(checkbox => checkbox.checked = false);
    updateLibrarySelectionCount();
}

function updateLibrarySelectionCount() {
    const count = document.querySelectorAll(
        ".library-document-checkbox:checked"
    ).length;
    const display = document.getElementById("library-selection-count");
    if (display) display.textContent = `${count} documents selected`;
}

function getSelectedLibraryDocumentIds() {
    return Array.from(document.querySelectorAll(
        ".library-document-checkbox:checked"
    )).map(checkbox => checkbox.value);
}

async function uploadReplacement(documentId, input) {
    const file = input.files && input.files[0];
    if (!file) return;

    if (!file.name.toLowerCase().endsWith(".pdf")) {
        alert("Please select a PDF file.");
        input.value = "";
        return;
    }

    if (!confirm(`Upload ${file.name} as a new version of ${documentId}? The active version will remain unchanged.`)) {
        input.value = "";
        return;
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
        const response = await fetch(
            `/api/documents/${encodeURIComponent(documentId)}/replace`,
            { method: "POST", body: formData }
        );
        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.error || `HTTP ${response.status}`);
        }

        alert(`Replacement uploaded. Candidate version: ${result.version_id || result.version?.version_id || "created"}. It is not active yet.`);
        await loadDocumentLibrary();
    } catch (error) {
        alert(`Replacement upload failed: ${error.message}`);
    } finally {
        input.value = "";
    }
}


async function runLibraryVersionAction(documentId, versionId, action) {
    const label = action === "activate" ? "Approve and activate" : "Rollback / reactivate";
    if (!confirm(`${label} ${documentId} ${versionId}? The active version will change.`)) return;

    try {
        const response = await fetch(
            `/api/documents/${encodeURIComponent(documentId)}/versions/${encodeURIComponent(versionId)}/${action}`,
            { method: "POST" }
        );
        const result = await response.json();
        if (!response.ok || !result.success) {
            throw new Error(result.error || `HTTP ${response.status}`);
        }
        alert(`${documentId}: ${versionId} is now active.`);
        await loadDocumentLibrary();
    } catch (error) {
        alert(`${label} failed: ${error.message}`);
    }
}

async function activateLibraryVersion(documentId, versionId) {
    return runLibraryVersionAction(documentId, versionId, "activate");
}

async function rollbackLibraryVersion(documentId, versionId) {
    return runLibraryVersionAction(documentId, versionId, "rollback");
}
