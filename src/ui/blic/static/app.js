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

    const fields = [
        { id: "blic-board", label: "Board" },
        { id: "blic-grade", label: "Class" },
        { id: "blic-subject", label: "Subject" },
        { id: "blic-category", label: "Source Category" }
    ];

    const controls = {};

    function populate(select, values) {
        select.replaceChildren();

        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Select...";
        select.appendChild(placeholder);

        values.forEach(value => {
            const option = document.createElement("option");
            option.value = value;
            option.textContent = value;
            select.appendChild(option);
        });
    }

    fields.forEach(field => {
        const group = document.createElement("div");
        group.className = "form-group";

        const label = document.createElement("label");
        label.htmlFor = field.id;
        label.textContent = field.label;

        const select = document.createElement("select");
        select.id = field.id;
        select.required = true;

        group.append(label, select);
        container.appendChild(group);
        controls[field.id] = select;
    });

    populate(controls["blic-board"], taxonomy.boards || []);
    populate(
        controls["blic-category"],
        taxonomy.source_categories || []
    );

    function updateBoardOptions() {
        const board = controls["blic-board"].value;

        populate(
            controls["blic-grade"],
            (taxonomy.classes || {})[board] || []
        );

        populate(
            controls["blic-subject"],
            (taxonomy.subjects || {})[board] || []
        );
    }

    controls["blic-board"].addEventListener("change", updateBoardOptions);

    if ((taxonomy.boards || []).length) {
        controls["blic-board"].value = taxonomy.boards[0];
        updateBoardOptions();
    }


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

        const folderControls = [
            "blic-board",
            "blic-grade",
            "blic-subject",
            "blic-category"
        ];

        const selection = {};
        for (const id of folderControls) {
            const control = document.getElementById(id);
            if (!control || !control.value) {
                showMessage(
                    "blic-upload-result",
                    "Complete all Folder Management selections first.",
                    "error"
                );
                return;
            }

            selection[id] = control.value;
        }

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
        formData.append("board", selection["blic-board"]);
        formData.append("grade", selection["blic-grade"]);
        formData.append("subject", selection["blic-subject"]);
        formData.append("category", selection["blic-category"]);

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
        panel.replaceChildren(previewButton, executeButton, results);

        renderPendingDocuments();
    } catch (error) {
        showMessage(
            "pending-documents-content",
            `Pending documents loading failed: ${error.message}`,
            "error"
        );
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
});
