let reportChart = null;
let hotspotChart = null;
const userId = sessionStorage.getItem("user_id");
const userRole = sessionStorage.getItem("user_role");

const API = "https://mfoundit.onrender.com";

function showMessage(message, type = "success") {
    let box = document.getElementById("adminStatusMessage");

    if (!box) {
        box = document.createElement("p");
        box.id = "adminStatusMessage";
        box.style.cssText =
            "position:fixed;top:18px;right:20px;z-index:9999;padding:12px 18px;border-radius:8px;background:#173F35;color:white;max-width:320px;box-shadow:0 4px 14px #0002;";
        document.body.appendChild(box);
    }

    box.textContent = message;
    box.style.background = type === "error" ? "#A94442" : "#173F35";
}

function isAdmin() {
    return Boolean(userId && userRole &&
        userRole.toLowerCase() === "admin");
}

if (!userId) {
    window.location.href = "login.html";
} else if (!isAdmin()) {
    window.location.href = "dashboard.html";
}

// Two-click confirmation inside the page
function askInlineConfirmation(button, message, action) {
    if (button.dataset.confirming === "true") {
        button.dataset.confirming = "false";
        action();
        return;
    }

    button.dataset.confirming = "true";
    const originalText = button.textContent;
    button.textContent = "Confirm? Click again";

    showMessage(message, "error");

    button.addEventListener("blur", function resetButton() {
        button.dataset.confirming = "false";
        button.textContent = originalText;
        button.removeEventListener("blur", resetButton);
    }, { once: true });
}

async function loadAdminStats() {
    try {
        const response = await fetch(
            `${API}/admin/stats?user_id=${userId}`
        );

        if (!response.ok) throw new Error();

        const data = await response.json();

        document.getElementById("totalReports").textContent = data.total;
        document.getElementById("lostReports").textContent = data.lost;
        document.getElementById("foundReports").textContent = data.found;

        const ctx = document.getElementById("reportChart");

        if (ctx) {
            if (reportChart) reportChart.destroy();

            reportChart = new Chart(ctx, {
                type: "doughnut",
                data: {
                    labels: ["Lost Reports", "Found Reports"],
                    datasets: [{
                        data: [Number(data.lost), Number(data.found)],
                        backgroundColor: ["#E6A17E", "#173F35"],
                        borderWidth: 0
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    cutout: "65%",
                    plugins: {
                        legend: {
                            position: "bottom",
                            labels: { usePointStyle: true, padding: 18 }
                        }
                    }
                }
            });
        }

    } catch (error) {
        console.error("Admin stats error:", error);
        showMessage("Unable to load dashboard statistics.", "error");
    }
}

// PENDING CLAIMS

// PENDING CLAIMS
async function loadPendingClaims() {
    const container = document.getElementById("claimsContainer");
    if (!container) return;

    try {
        const response = await fetch(
            `${API}/admin/claims?user_id=${userId}`
        );

        if (!response.ok) throw new Error();

        const claims = await response.json();
        container.innerHTML = "";

        if (claims.length === 0) {
            container.textContent = "No pending claims.";
            return;
        }

        claims.forEach(claim => {
            const card = document.createElement("div");
            card.className = "admin-card";

            const title = document.createElement("h3");
            title.textContent = claim.item_name;

            const student = document.createElement("p");
            student.textContent =
                "Claimant: " + (claim.claimant_name || claim.student_name || "Not available");

            const phone = document.createElement("p");
            phone.textContent =
                "Phone: " + (claim.claimant_phone || "Not available");

            const email = document.createElement("p");
            email.textContent =
                "Email: " + (claim.claimant_email || "Not available");

            const details = document.createElement("p");
            details.textContent =
                "Claim Details: " + claim.claim_details;

            const status = document.createElement("p");
            status.textContent = "Status: " + claim.status;

            card.append(
                title,
                student,
                phone,
                email,
                details,
                status
            );

            if (claim.status === "pending") {
                const approve = document.createElement("button");
                approve.textContent = "Approve";
                approve.onclick = () =>
                    updateClaim(claim.claim_id, "approved");

                const reject = document.createElement("button");
                reject.textContent = "Reject";
                reject.onclick = () =>
                    updateClaim(claim.claim_id, "rejected");

                card.append(approve, reject);
            }

            container.appendChild(card);
        });

    } catch (error) {
        console.error(error);
        container.textContent = "Could not load pending claims.";
    }
}


// APPROVE / REJECT CLAIM
async function updateClaim(claimId, status) {
    try {
        const response = await fetch(
            `${API}/admin/claims/${claimId}`,
            {
                method: "PUT",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    user_id: userId,
                    status: status
                })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            showMessage(
                result.error || "Unable to update claim.",
                "error"
            );
            return;
        }

        showMessage(result.message || "Claim updated successfully!");

        // Refresh admin data
        await loadPendingClaims();
        await loadAdminStats();
        await loadAdminReports();

    } catch (error) {
        console.error("Claim update error:", error);
        showMessage("Could not connect to the server.", "error");
    }
}

// REPORT MANAGEMENT
let allAdminReports = [];
let reportTypeFilter = "all";

function formatReportDate(value) {
    if (!value) return "No date";
    const date = new Date(value);
    if (isNaN(date)) return "No date";
    return date.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        timeZone: "UTC"
    });
}

function displayAdminReports() {
    const list = document.getElementById("reportList");
    const count = document.getElementById("reportCount");
    const search = (document.getElementById("reportSearch")?.value || "")
        .trim().toLowerCase();

    if (!list) return;

    const filtered = allAdminReports.filter(report => {
        const typeOk =
            reportTypeFilter === "all" ||
            (report.item_type || "").toLowerCase() === reportTypeFilter;

        const text = [
            report.item_name, report.category, report.location,
            report.status, report.description
        ].join(" ").toLowerCase();

        return typeOk && text.includes(search);
    });

    count.textContent =
        filtered.length + (filtered.length === 1 ? " report" : " reports");

    list.innerHTML = "";

    if (filtered.length === 0) {
        const empty = document.createElement("p");
        empty.className = "report-empty";
        empty.textContent = "No matching reports found.";
        list.appendChild(empty);
        return;
    }

    filtered.forEach(report => {
        const type = (report.item_type || "").toLowerCase();
        const status = (report.status || "reported").toLowerCase();

        const card = document.createElement("div");
        card.className = "report-card";
        card.dataset.id = report.item_id;

        // IMAGE
        const imageBox = document.createElement("div");
        imageBox.className = "report-image";

        if (report.image) {
            const photo = document.createElement("img");
            photo.src = report.image.startsWith("http")
                ? report.image
                : `${API}/${report.image}`;
            photo.alt = report.item_name || "Item photo";
            photo.loading = "lazy";
            imageBox.appendChild(photo);
        } else {
            imageBox.textContent = "No photo";
            imageBox.classList.add("no-photo");
        }

        // BODY
        const body = document.createElement("div");
        body.className = "report-body";

        const badges = document.createElement("div");
        badges.className = "report-badges";

        const typeBadge = document.createElement("span");
        typeBadge.className = "report-badge " + (type === "found" ? "found" : "lost");
        typeBadge.textContent = type === "found" ? "Found" : "Lost";

        const statusBadge = document.createElement("span");
        statusBadge.className = "report-badge status-" + status.replace(/[^a-z]/g, "");
        statusBadge.textContent = status.charAt(0).toUpperCase() + status.slice(1);

        badges.append(typeBadge, statusBadge);

        const title = document.createElement("h3");
        title.textContent = report.item_name || "Unnamed item";

        const details = document.createElement("div");
        details.className = "report-details";

        [
            ["Category", report.category],
            ["Location", report.location],
            ["Date", formatReportDate(report.item_date)]
        ].forEach(([label, value]) => {
            const row = document.createElement("div");
            row.className = "report-row";

            const key = document.createElement("span");
            key.className = "report-key";
            key.textContent = label;

            const val = document.createElement("span");
            val.className = "report-val";
            val.textContent = value || "Not provided";

            row.append(key, val);
            details.appendChild(row);
        });

        // REMOVE BUTTON (two-click confirmation)
        const deleteBtn = document.createElement("button");
        deleteBtn.type = "button";
        deleteBtn.className = "report-remove";
        deleteBtn.textContent = "Remove Report";

        deleteBtn.onclick = () => askInlineConfirmation(
            deleteBtn,
            "Click again to permanently remove this report.",
            () => updateReport(report.item_id, "delete")
        );

        body.append(badges, title, details, deleteBtn);
        card.append(imageBox, body);
        list.appendChild(card);
    });
}

async function loadAdminReports() {
    const container = document.getElementById("reportsContainer");
    if (!container) return;

    try {
        const response = await fetch(
            `${API}/admin/reports?user_id=${userId}`
        );

        if (!response.ok) throw new Error("Request failed");

        allAdminReports = await response.json();

        // Keep the search text and filter if the list is reloaded
        const oldSearch = document.getElementById("reportSearch")?.value || "";

        container.innerHTML = "";

        const toolbar = document.createElement("div");
        toolbar.className = "report-toolbar";

        const search = document.createElement("input");
        search.type = "text";
        search.id = "reportSearch";
        search.value = oldSearch;
        search.placeholder = "Search by item, category, location or status...";
        search.addEventListener("input", displayAdminReports);

        const filters = document.createElement("div");
        filters.className = "report-filters";

        [["all", "All"], ["lost", "Lost"], ["found", "Found"]].forEach(([value, label]) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label;
            button.className =
                "report-filter" + (value === reportTypeFilter ? " active" : "");
            button.addEventListener("click", () => {
                reportTypeFilter = value;
                filters.querySelectorAll("button").forEach(b =>
                    b.classList.toggle("active", b === button)
                );
                displayAdminReports();
            });
            filters.appendChild(button);
        });

        const count = document.createElement("span");
        count.id = "reportCount";
        count.className = "report-count";

        toolbar.append(search, filters, count);

        const list = document.createElement("div");
        list.id = "reportList";
        list.className = "report-grid";

        container.append(toolbar, list);

        if (allAdminReports.length === 0) {
            count.textContent = "0 reports";
            list.textContent = "No reports available.";
            return;
        }

        displayAdminReports();
    } catch (error) {
        console.error(error);
        container.textContent = "Could not load reports.";
    }
}

async function updateReport(itemId, action) {
    const card = document.querySelector(`.report-card[data-id="${itemId}"]`);
    const button = card ? card.querySelector(".report-remove") : null;

    if (button) {
        button.disabled = true;
        button.textContent = "Removing...";
    }

    try {
        const response = await fetch(
            `${API}/admin/reports/${itemId}`,
            {
                method: action === "return" ? "PUT" : "DELETE",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: userId })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            showMessage(result.error || "Unable to update report.", "error");
            if (button) {
                button.disabled = false;
                button.textContent = "Remove Report";
            }
            return;
        }

        showMessage(result.message || "Report removed.");

        // Take the card off the page straight away
        const finishRemoval = () => {
            allAdminReports = allAdminReports.filter(
                report => String(report.item_id) !== String(itemId)
            );
            displayAdminReports();
        };

        if (card) {
            card.classList.add("removing");
            setTimeout(finishRemoval, 300);
        } else {
            finishRemoval();
        }

        // Refresh the numbers, charts and lists that used this report
        loadAdminStats();
        loadHotspots();
        loadCategoryChart();
        loadReporterContacts();
        loadPendingClaims();
    } catch (error) {
        console.error(error);
        showMessage("Could not complete the report action.", "error");
        if (button) {
            button.disabled = false;
            button.textContent = "Remove Report";
        }
    }
}

// STUDENT MANAGEMENT
let allStudents = [];

let studentFilter = "all";

async function loadStudents() {
    const container = document.getElementById("usersContainer");
    if (!container) return;

    container.textContent = "Loading students...";

    try {
        const response = await fetch(
            `${API}/admin/users?user_id=${userId}`
        );

        const data = await response.json();
        if (!response.ok) throw new Error(data.error || "Unable to load students");

        allStudents = data;
        container.innerHTML = "";

        // TOOLBAR: search + role filter + count
        const toolbar = document.createElement("div");
        toolbar.className = "student-toolbar";

        const search = document.createElement("input");
        search.type = "text";
        search.id = "studentSearch";
        search.placeholder = "Search by name, email or student ID...";
        search.addEventListener("input", () => displayStudents(search.value));

        const filters = document.createElement("div");
        filters.className = "student-filters";

        [["all", "All"], ["student", "Students"], ["staff", "Staff"]].forEach(([value, label]) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label;
            button.className = "student-filter" + (value === "all" ? " active" : "");
            button.addEventListener("click", () => {
                studentFilter = value;
                filters.querySelectorAll("button").forEach(b =>
                    b.classList.toggle("active", b === button)
                );
                displayStudents(search.value);
            });
            filters.appendChild(button);
        });

        const count = document.createElement("span");
        count.id = "studentCount";
        count.className = "student-count";

        toolbar.append(search, filters, count);

        const list = document.createElement("div");
        list.id = "studentList";
        list.className = "student-grid";

        container.append(toolbar, list);

        displayStudents("");
    } catch (error) {
        console.error(error);
        container.textContent = error.message;
    }
}

function displayStudents(searchText) {
    const list = document.getElementById("studentList");
    const count = document.getElementById("studentCount");
    if (!list) return;

    const search = (searchText || "").toLowerCase();
    list.innerHTML = "";

    const filtered = allStudents.filter(student => {
        const role = (student.role || "").toLowerCase();
        const roleOk = studentFilter === "all" || role === studentFilter;

        const textOk =
            (student.name || "").toLowerCase().includes(search) ||
            (student.email || "").toLowerCase().includes(search) ||
            String(student.student_id || "").toLowerCase().includes(search);

        return roleOk && textOk;
    });

    if (count) {
        count.textContent =
            filtered.length + (filtered.length === 1 ? " account" : " accounts");
    }

    if (filtered.length === 0) {
        const empty = document.createElement("p");
        empty.className = "student-empty";
        empty.textContent = "No matching students found.";
        list.appendChild(empty);
        return;
    }

    filtered.forEach(student => {
        const role = (student.role || "student").toLowerCase();
        const card = document.createElement("div");
        card.className = "student-card";

        // TOP: avatar, name, role badge
        const top = document.createElement("div");
        top.className = "student-top";

        const avatar = document.createElement("span");
        avatar.className = "student-avatar";
        avatar.textContent = (student.name || "?").trim().charAt(0).toUpperCase();

        const who = document.createElement("div");
        who.className = "student-who";

        const name = document.createElement("h3");
        name.textContent = student.name || "Unnamed";

        const badge = document.createElement("span");
        badge.className = "student-badge " + role;
        badge.textContent = role.charAt(0).toUpperCase() + role.slice(1);

        who.append(name, badge);
        top.append(avatar, who);

        // DETAILS
        const rows = document.createElement("div");
        rows.className = "student-rows";

        const makeRow = (label, value) => {
            const row = document.createElement("div");
            row.className = "student-row";

            const key = document.createElement("span");
            key.className = "student-key";
            key.textContent = label;

            const val = document.createElement("span");
            val.className = "student-val";
            val.textContent = value || "Not provided";

            row.append(key, val);
            return row;
        };

        const registered = student.created_at
            ? new Date(student.created_at).toLocaleDateString("en-IN", {
                day: "2-digit", month: "short", year: "numeric"
            })
            : "Unknown";

        rows.append(
            makeRow("Email", student.email),
            makeRow("Student ID", student.student_id),
            makeRow("Registered", registered)
        );

        // REMOVE BUTTON (two-click confirmation)
        const removeBtn = document.createElement("button");
        removeBtn.type = "button";
        removeBtn.className = "student-remove";
        removeBtn.textContent = "Remove Account";

        removeBtn.onclick = () => askInlineConfirmation(
            removeBtn,
            "Click again to remove this student account.",
            () => removeStudent(student.user_id)
        );

        card.append(top, rows, removeBtn);
        list.appendChild(card);
    });
}

async function removeStudent(studentId) {
    try {
        const response = await fetch(
            `${API}/admin/users/${studentId}`,
            {
                method: "DELETE",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: userId })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            showMessage(result.error || "Could not remove student.", "error");
            return;
        }

        showMessage(result.message || "Student removed.");
        loadStudents();
    } catch (error) {
        console.error(error);
        showMessage("Could not remove student.", "error");
    }
}

// CAMPUS HOTSPOT ANALYTICS
async function loadHotspots() {
    const list = document.getElementById("hotspotList");

    try {
        const response = await fetch(
            `${API}/admin/hotspots?user_id=${userId}`
        );

        if (!response.ok) throw new Error("Request failed");

        const hotspots = (await response.json()).map(place => ({
            location: place.location || "Unknown",
            total: Number(place.total) || 0,
            lost: Number(place.lost) || 0,
            found: Number(place.found) || 0
        }));

        hotspots.sort((a, b) => b.total - a.total);

        // KEY NUMBERS
        const totalLost = hotspots.reduce((sum, p) => sum + p.lost, 0);
        const totalFound = hotspots.reduce((sum, p) => sum + p.found, 0);
        const totalAll = totalLost + totalFound;

        document.getElementById("kpiLocations").textContent = hotspots.length;
        document.getElementById("kpiRatio").textContent =
            totalLost + " : " + totalFound;
        document.getElementById("kpiRatioSub").textContent = totalAll
            ? Math.round((totalLost / totalAll) * 100) + "% of reports are lost items"
            : "No reports yet";

        if (hotspots.length > 0) {
            document.getElementById("kpiTopLocation").textContent =
                hotspots[0].location;
            document.getElementById("kpiTopCount").textContent =
                hotspots[0].total + (hotspots[0].total === 1 ? " report" : " reports");
        }

        // RANKED LIST (top 8)
        if (list) {
            list.innerHTML = "";

            if (hotspots.length === 0) {
                const empty = document.createElement("p");
                empty.className = "analytics-empty";
                empty.textContent = "No reports yet. Hotspots will appear here.";
                list.appendChild(empty);
            } else {
                const max = hotspots[0].total;

                hotspots.slice(0, 8).forEach((place, index) => {
                    const row = document.createElement("div");
                    row.className = "hotspot-row";

                    const rank = document.createElement("span");
                    rank.className = "hotspot-rank";
                    rank.textContent = index + 1;

                    const name = document.createElement("span");
                    name.className = "hotspot-name";
                    name.textContent = place.location;
                    name.title = place.location;

                    const track = document.createElement("div");
                    track.className = "hotspot-track";
                    track.title = place.lost + " lost, " + place.found + " found";

                    const lostBar = document.createElement("div");
                    lostBar.className = "hotspot-lost";
                    lostBar.style.width = (place.lost / max * 100) + "%";

                    const foundBar = document.createElement("div");
                    foundBar.className = "hotspot-found";
                    foundBar.style.width = (place.found / max * 100) + "%";

                    track.append(lostBar, foundBar);

                    const total = document.createElement("span");
                    total.className = "hotspot-total";
                    total.textContent = place.total;

                    row.append(rank, name, track, total);
                    list.appendChild(row);
                });

                const legend = document.createElement("div");
                legend.className = "hotspot-legend";
                legend.innerHTML =
                    '<span><i style="background:#E6A17E"></i>Lost</span>' +
                    '<span><i style="background:#173F35"></i>Found</span>';
                list.appendChild(legend);
            }
        }

    } catch (error) {
        console.error(error);
        if (list) list.textContent = "Unable to load campus analytics.";
        showMessage("Unable to load campus analytics.", "error");
    }
}

// REPORTS BY CATEGORY CHART
let categoryChart = null;

async function loadCategoryChart() {
    const ctx = document.getElementById("categoryChart");
    if (!ctx) return;

    try {
        const response = await fetch(
            `${API}/admin/reports?user_id=${userId}`
        );

        if (!response.ok) throw new Error("Request failed");

        const reports = await response.json();
        const counts = {};

        reports.forEach(report => {
            const name = report.category || "Other";
            counts[name] = (counts[name] || 0) + 1;
        });

        const categories = Object.entries(counts)
            .sort((a, b) => b[1] - a[1])
            .slice(0, 8);

        if (categoryChart) categoryChart.destroy();

        categoryChart = new Chart(ctx, {
            type: "bar",
            data: {
                labels: categories.map(c => c[0]),
                datasets: [{
                    label: "Reports",
                    data: categories.map(c => c[1]),
                    backgroundColor: "#315D50",
                    borderRadius: 6,
                    maxBarThickness: 46
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { grid: { display: false } },
                    y: {
                        beginAtZero: true,
                        ticks: { precision: 0 },
                        grid: { color: "#ECEEE8" }
                    }
                },
                plugins: { legend: { display: false } }
            }
        });
    } catch (error) {
        console.error(error);
        showMessage("Unable to load category chart.", "error");
    }
}

// CONTACT MESSAGES
let allContactMessages = [];
let contactMessageFilter = "all";

async function setMessageRead(messageId, isRead) {
    try {
        const response = await fetch(
            `${API}/admin/contact-messages/${messageId}/read`,
            {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: userId, is_read: isRead })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            showMessage(result.error || "Unable to update message.", "error");
            return;
        }

        const message = allContactMessages.find(
            item => String(item.message_id) === String(messageId)
        );
        if (message) message.is_read = isRead ? 1 : 0;

        displayContactMessages();
    } catch (error) {
        console.error(error);
        showMessage("Could not update the message.", "error");
    }
}

async function deleteContactMessage(messageId, card, button) {
    button.disabled = true;
    button.textContent = "Deleting...";

    try {
        const response = await fetch(
            `${API}/admin/contact-messages/${messageId}`,
            {
                method: "DELETE",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ user_id: userId })
            }
        );

        const result = await response.json();

        if (!response.ok) {
            showMessage(result.error || "Unable to delete message.", "error");
            button.disabled = false;
            button.textContent = "Delete";
            return;
        }

        showMessage(result.message || "Message deleted.");

        card.classList.add("removing");

        setTimeout(() => {
            allContactMessages = allContactMessages.filter(
                item => String(item.message_id) !== String(messageId)
            );
            displayContactMessages();
        }, 300);
    } catch (error) {
        console.error(error);
        showMessage("Could not delete the message.", "error");
        button.disabled = false;
        button.textContent = "Delete";
    }
}

function displayContactMessages() {
    const list = document.getElementById("contactMessageList");
    const count = document.getElementById("contactMessageCount");
    const search = (document.getElementById("contactMessageSearch")?.value || "")
        .trim().toLowerCase();

    if (!list) return;

    const unreadTotal = allContactMessages.filter(
        message => !Number(message.is_read)
    ).length;

    const unreadButton = document.getElementById("unreadFilterButton");
    if (unreadButton) {
        unreadButton.textContent = unreadTotal > 0
            ? "Unread (" + unreadTotal + ")"
            : "Unread";
    }

    const filtered = allContactMessages.filter(message => {
        const filterOk =
            contactMessageFilter === "all" || !Number(message.is_read);

        const textOk = [message.name, message.email, message.message]
            .join(" ").toLowerCase().includes(search);

        return filterOk && textOk;
    });

    count.textContent =
        filtered.length + (filtered.length === 1 ? " message" : " messages");

    list.innerHTML = "";

    if (filtered.length === 0) {
        const empty = document.createElement("p");
        empty.className = "message-empty";
        empty.textContent = contactMessageFilter === "unread"
            ? "No unread messages. You're all caught up!"
            : "No matching messages found.";
        list.appendChild(empty);
        return;
    }

    filtered.forEach(message => {
        const isRead = Number(message.is_read) === 1;

        const card = document.createElement("div");
        card.className = "message-card" + (isRead ? "" : " unread");

        // TOP: avatar, name, email, date
        const top = document.createElement("div");
        top.className = "message-top";

        const avatar = document.createElement("span");
        avatar.className = "message-avatar";
        avatar.textContent = (message.name || "?").trim().charAt(0).toUpperCase();

        const who = document.createElement("div");
        who.className = "message-who";

        const nameRow = document.createElement("div");
        nameRow.className = "message-name-row";

        const name = document.createElement("h3");
        name.textContent = message.name || "Unknown sender";
        nameRow.appendChild(name);

        if (!isRead) {
            const newBadge = document.createElement("span");
            newBadge.className = "message-new";
            newBadge.textContent = "New";
            nameRow.appendChild(newBadge);
        }

        const email = document.createElement("a");
        email.className = "message-email";
        email.textContent = message.email || "No email";
        if (message.email) email.href = "mailto:" + message.email;

        who.append(nameRow, email);

        const date = document.createElement("span");
        date.className = "message-date";
        const received = new Date(message.created_at);
        date.textContent = isNaN(received)
            ? ""
            : received.toLocaleDateString("en-IN", {
                day: "2-digit", month: "short", year: "numeric"
            }) + ", " + received.toLocaleTimeString("en-IN", {
                hour: "2-digit", minute: "2-digit"
            });

        top.append(avatar, who, date);

        // MESSAGE BODY
        const body = document.createElement("p");
        body.className = "message-body";
        body.textContent = message.message || "";

        // ACTIONS
        const actions = document.createElement("div");
        actions.className = "message-actions";

        if (message.email) {
            const reply = document.createElement("a");
            reply.className = "message-reply";
            reply.textContent = "Reply by Email";
            reply.href =
                "mailto:" + message.email +
                "?subject=" + encodeURIComponent("Re: Your message to FOUNDIT");
            actions.appendChild(reply);
        }

        const readButton = document.createElement("button");
        readButton.type = "button";
        readButton.className = "message-read-btn";
        readButton.textContent = isRead ? "Mark as Unread" : "Mark as Read";
        readButton.onclick = () => setMessageRead(message.message_id, !isRead);
        actions.appendChild(readButton);

        const deleteButton = document.createElement("button");
        deleteButton.type = "button";
        deleteButton.className = "message-delete-btn";
        deleteButton.textContent = "Delete";
        deleteButton.onclick = () => askInlineConfirmation(
            deleteButton,
            "Click again to permanently delete this message.",
            () => deleteContactMessage(message.message_id, card, deleteButton)
        );
        actions.appendChild(deleteButton);

        card.append(top, body, actions);
        list.appendChild(card);
    });
}

async function loadContactMessages() {
    const container = document.getElementById("contactMessagesContainer");
    if (!container) return;

    container.textContent = "Loading contact messages...";

    try {
        const response = await fetch(
            `${API}/admin/contact-messages?user_id=${userId}`
        );

        const messages = await response.json();

        if (!response.ok) {
            throw new Error(messages.error || "Unable to load messages");
        }

        allContactMessages = messages;

        container.innerHTML = "";

        const toolbar = document.createElement("div");
        toolbar.className = "message-toolbar";

        const search = document.createElement("input");
        search.type = "text";
        search.id = "contactMessageSearch";
        search.placeholder = "Search by name, email or message...";
        search.addEventListener("input", displayContactMessages);

        const filters = document.createElement("div");
        filters.className = "message-filters";

        [["all", "All", ""], ["unread", "Unread", "unreadFilterButton"]].forEach(
            ([value, label, id]) => {
                const button = document.createElement("button");
                button.type = "button";
                button.textContent = label;
                if (id) button.id = id;
                button.className =
                    "message-filter" + (value === contactMessageFilter ? " active" : "");
                button.addEventListener("click", () => {
                    contactMessageFilter = value;
                    filters.querySelectorAll("button").forEach(b =>
                        b.classList.toggle("active", b === button)
                    );
                    displayContactMessages();
                });
                filters.appendChild(button);
            }
        );

        const count = document.createElement("span");
        count.id = "contactMessageCount";
        count.className = "message-count";

        toolbar.append(search, filters, count);

        const list = document.createElement("div");
        list.id = "contactMessageList";
        list.className = "message-grid";

        container.append(toolbar, list);

        if (messages.length === 0) {
            count.textContent = "0 messages";
            list.textContent = "No contact messages received yet.";
            return;
        }

        displayContactMessages();
    } catch (error) {
        console.error(error);
        container.textContent = "Could not load contact messages.";
    }
}


let allReporterContacts = [];
let reporterFilter = "all";

function formatContactDate(value) {
    if (!value) return "No date";
    const date = new Date(value);
    if (isNaN(date)) return "No date";
    return date.toLocaleDateString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
        timeZone: "UTC"
    });
}

function makeContactRow(label, value, href) {
    const row = document.createElement("div");
    row.className = "contact-row";

    const key = document.createElement("span");
    key.className = "contact-key";
    key.textContent = label;

    row.appendChild(key);

    if (value && href) {
        const link = document.createElement("a");
        link.className = "contact-value";
        link.href = href;
        link.textContent = value;
        row.appendChild(link);
    } else {
        const text = document.createElement("span");
        text.className = value ? "contact-value" : "contact-value contact-missing";
        text.textContent = value || "Not provided";
        row.appendChild(text);
    }

    return row;
}

function displayReporterContacts() {
    const list = document.getElementById("reporterContactList");
    const count = document.getElementById("reporterContactCount");
    const search = (document.getElementById("reporterSearch")?.value || "")
        .trim().toLowerCase();

    if (!list) return;

    const filtered = allReporterContacts.filter(contact => {
        const typeOk =
            reporterFilter === "all" ||
            (contact.item_type || "").toLowerCase() === reporterFilter;

        const text = [
            contact.item_name, contact.location, contact.reporter_name,
            contact.reporter_phone, contact.reporter_email
        ].join(" ").toLowerCase();

        return typeOk && text.includes(search);
    });

    count.textContent =
        filtered.length + (filtered.length === 1 ? " contact" : " contacts");

    list.innerHTML = "";

    if (filtered.length === 0) {
        const empty = document.createElement("p");
        empty.className = "contact-empty";
        empty.textContent = "No matching contacts found.";
        list.appendChild(empty);
        return;
    }

    filtered.forEach(contact => {
        const type = (contact.item_type || "").toLowerCase();
        const card = document.createElement("div");
        card.className = "contact-card";

        // HEADER: item name + type badge
        const header = document.createElement("div");
        header.className = "contact-card-header";

        const title = document.createElement("h3");
        title.textContent = contact.item_name || "Unnamed item";

        const badge = document.createElement("span");
        badge.className = "contact-badge " + (type === "found" ? "found" : "lost");
        badge.textContent = type === "found" ? "Found" : "Lost";

        header.append(title, badge);

        // META: location + date
        const meta = document.createElement("p");
        meta.className = "contact-meta";
        meta.textContent =
            (contact.location || "Unknown location") + "  ·  " +
            formatContactDate(contact.item_date);

        // REPORTER
        const person = document.createElement("div");
        person.className = "contact-person";

        const avatar = document.createElement("span");
        avatar.className = "contact-avatar";
        avatar.textContent =
            (contact.reporter_name || "?").trim().charAt(0).toUpperCase();

        const personText = document.createElement("div");
        const personName = document.createElement("strong");
        personName.textContent = contact.reporter_name || "Unknown reporter";
        const personRole = document.createElement("small");
        personRole.textContent = "Reporter";
        personText.append(personName, personRole);

        person.append(avatar, personText);

        // CONTACT ROWS
        const rows = document.createElement("div");
        rows.className = "contact-rows";
        rows.append(
            makeContactRow(
                "Phone", contact.reporter_phone,
                contact.reporter_phone ? "tel:" + contact.reporter_phone : ""
            ),
            makeContactRow(
                "Email", contact.reporter_email,
                contact.reporter_email ? "mailto:" + contact.reporter_email : ""
            )
        );

        card.append(header, meta, person, rows);
        list.appendChild(card);
    });
}

async function loadReporterContacts() {
    const container = document.getElementById("reporterContactsContainer");

    if (!container) return;

    try {
        const response = await fetch(
            `${API}/admin/reporter-contacts?user_id=${userId}`
        );

        const contacts = await response.json();

        if (!response.ok) {
            container.textContent = contacts.error || "Unable to load contacts.";
            return;
        }

        allReporterContacts = contacts;

        container.innerHTML = "";

        // TOOLBAR: search + filter + count
        const toolbar = document.createElement("div");
        toolbar.className = "contact-toolbar";

        const search = document.createElement("input");
        search.type = "text";
        search.id = "reporterSearch";
        search.placeholder = "Search by item, reporter, phone, email or location...";
        search.addEventListener("input", displayReporterContacts);

        const filters = document.createElement("div");
        filters.className = "contact-filters";

        [["all", "All"], ["lost", "Lost"], ["found", "Found"]].forEach(([value, label]) => {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = label;
            button.className = "contact-filter" + (value === "all" ? " active" : "");
            button.addEventListener("click", () => {
                reporterFilter = value;
                filters.querySelectorAll("button").forEach(b =>
                    b.classList.toggle("active", b === button)
                );
                displayReporterContacts();
            });
            filters.appendChild(button);
        });

        const count = document.createElement("span");
        count.id = "reporterContactCount";
        count.className = "contact-count";

        toolbar.append(search, filters, count);

        const list = document.createElement("div");
        list.id = "reporterContactList";
        list.className = "contact-grid";

        container.append(toolbar, list);

        if (contacts.length === 0) {
            count.textContent = "0 contacts";
            list.textContent = "No reporter contacts found.";
            return;
        }

        displayReporterContacts();

    } catch (error) {
        container.textContent = "Unable to load reporter contacts.";
        console.error(error);
    }
}

// LOAD ALL ADMIN DATA
if (isAdmin()) {
    loadAdminStats();
    loadPendingClaims();
    loadAdminReports();
    loadStudents();
    loadHotspots();
    loadCategoryChart();
    loadContactMessages();
    loadReporterContacts();
}
// ADMIN NOTIFICATIONS
const notificationToggle = document.getElementById("notificationToggle");
const notificationPopup = document.getElementById("notificationPopup");
const closeNotifications = document.getElementById("closeNotifications");
const notificationsContainer = document.getElementById("notificationsContainer");
const notificationCount = document.getElementById("notificationCount");

async function loadAdminNotifications() {
    if (!notificationsContainer || !notificationCount) return;

    try {
        const response = await fetch(
            `${API}/notifications/${userId}`
        );

        if (!response.ok) {
            throw new Error("Unable to load notifications");
        }

        const notifications = await response.json();

        const unreadCount = notifications.filter(
            n => Number(n.is_read) === 0
        ).length;

        notificationCount.textContent = unreadCount;
        notificationCount.style.display =
            unreadCount > 0 ? "flex" : "none";

        notificationsContainer.innerHTML = "";

        if (notifications.length === 0) {
            notificationsContainer.textContent = "No notifications yet.";
            return;
        }

        notifications.forEach(n => {
            const card = document.createElement("div");
            card.className = "admin-notification-item";

            if (Number(n.is_read) === 0) {
                card.classList.add("unread");
            }

            const message = document.createElement("p");
            message.textContent = n.message;
            card.appendChild(message);

            if (Number(n.is_read) === 0) {
                const button = document.createElement("button");
                button.className = "admin-mark-read-btn";
                button.textContent = "Mark as Read";
                button.dataset.id = n.notification_id;
                card.appendChild(button);
            } else {
                const readLabel = document.createElement("small");
                readLabel.textContent = "Read";
                card.appendChild(readLabel);
            }

            notificationsContainer.appendChild(card);
        });

    } catch (error) {
        console.error("Admin notification error:", error);
        notificationsContainer.textContent =
            "Unable to load notifications.";
    }
}

// OPEN NOTIFICATION DROPDOWN
if (notificationToggle && notificationPopup) {
    notificationToggle.addEventListener("click", () => {
        notificationPopup.classList.toggle("show");
        loadAdminNotifications();
    });
}

// CLOSE BUTTON
if (closeNotifications && notificationPopup) {
    closeNotifications.addEventListener("click", () => {
        notificationPopup.classList.remove("show");
    });
}

// CLOSE WHEN CLICKING OUTSIDE
document.addEventListener("click", function(event) {
    if (
        notificationPopup &&
        notificationToggle &&
        !notificationPopup.contains(event.target) &&
        !notificationToggle.contains(event.target)
    ) {
        notificationPopup.classList.remove("show");
    }
});

// MARK NOTIFICATION AS READ
if (notificationsContainer) {
    notificationsContainer.addEventListener("click", async function(event) {
        const button = event.target.closest(".admin-mark-read-btn");

        if (!button) return;

        button.disabled = true;

        try {
            const response = await fetch(
                `${API}/notifications/${button.dataset.id}/read`,
                {
                    method: "PUT",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        user_id: userId
                    })
                }
            );

            if (!response.ok) {
                throw new Error("Unable to mark as read");
            }

            await loadAdminNotifications();

        } catch (error) {
            console.error(error);
            button.disabled = false;
            alert("Unable to mark notification as read.");
        }
    });
}

// LOAD UNREAD COUNT WHEN ADMIN PAGE OPENS
if (isAdmin()) {
    loadAdminNotifications();
}
