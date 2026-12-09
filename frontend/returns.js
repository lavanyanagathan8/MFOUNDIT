
const userId = Number(sessionStorage.getItem("user_id"));
const container = document.getElementById("returnsContainer");

async function loadReturns() {
    if (!userId) {
        container.innerHTML = "Please login first.";
        return;
    }

    try {
        const response = await fetch(
            `http://127.0.0.1:5000/returns/${userId}`
        );

        const returns = await response.json();

        if (!response.ok) {
            container.innerHTML = returns.error || "Unable to load returns.";
            return;
        }

        if (returns.length === 0) {
            container.innerHTML = "<p>No return confirmations yet.</p>";
            return;
        }

        container.innerHTML = "";

        returns.forEach(record => {
            const isFinder = userId === record.finder_id;
            const confirmed = isFinder
                ? record.finder_confirmed
                : record.owner_confirmed;

            const bothConfirmed =
                record.finder_confirmed && record.owner_confirmed;

            const card = document.createElement("div");
            card.className = "return-card";

            card.innerHTML = `
                <h3>${escapeHTML(record.item_name)}</h3>
                <p>Location: ${escapeHTML(record.location)}</p>
                <p>Finder confirmation:
                    ${record.finder_confirmed ? "Confirmed" : "Pending"}
                </p>
                <p>Claimant confirmation:
                    ${record.owner_confirmed ? "Confirmed" : "Pending"}
                </p>
                <p class="return-status">
                    ${bothConfirmed
                        ? "Item successfully returned"
                        : "Waiting for both confirmations"}
                </p>
                <button
                    ${confirmed || bothConfirmed ? "disabled" : ""}
                    onclick="confirmReturn(${record.return_id})">
                    ${confirmed ? "Confirmed" :
                      isFinder ? "Confirm Handover" : "Confirm Receipt"}
                </button>
            `;

            container.appendChild(card);
        });

    } catch (error) {
        container.innerHTML = "Could not connect to the backend.";
    }
}

async function confirmReturn(returnId) {
    const response = await fetch(
        `http://127.0.0.1:5000/returns/${returnId}/confirm`,
        {
            method: "PUT",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ user_id: userId })
        }
    );

    const result = await response.json();

    if (!response.ok) {
        alert(result.error || "Confirmation failed.");
        return;
    }

    alert(result.message);
    loadReturns();
}

function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, char => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;"
    })[char]);
}

loadReturns();
