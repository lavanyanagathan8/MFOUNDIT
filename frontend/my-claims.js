
const container = document.getElementById("claimsContainer");

async function loadClaims() {
    const userId = sessionStorage.getItem("user_id");

    if (!userId) {
        container.textContent = "Please log in to view your claims.";
        return;
    }

    try {
        const response = await fetch(
            `http://127.0.0.1:5000/claims/${userId}`
        );

        const claims = await response.json();

        container.innerHTML = "";

        if (!response.ok) {
            container.textContent = claims.error || "Unable to load claims.";
            return;
        }

        if (claims.length === 0) {
            container.textContent = "You haven't submitted any claims yet.";
            return;
        }

        let pending = 0;
        let resolved = 0;

        claims.forEach(claim => {
            if (claim.status === "pending") pending++;
            else resolved++;

            const card = document.createElement("div");
            card.className = "claim-card";

            if (claim.image) {
                const photo = document.createElement("img");
                photo.src = `http://127.0.0.1:5000/${claim.image}`;
                photo.alt = claim.item_name;
                photo.onerror = () => photo.remove();
                card.appendChild(photo);
            }

            const title = document.createElement("h3");
            title.textContent = claim.item_name;

            const details = document.createElement("p");
            details.textContent = "Claim details: " + claim.claim_details;

            const location = document.createElement("p");
            location.textContent = "Location: " + (claim.location || "Not specified");

            const date = document.createElement("p");
            const formattedDate = claim.created_at
                ? new Date(claim.created_at).toLocaleDateString("en-IN")
                : "Not available";
            date.textContent = "Submitted: " + formattedDate;

            const status = document.createElement("span");
            status.className = "claim-status " + claim.status.toLowerCase();
            status.textContent = claim.status.toUpperCase();

            card.append(title, details, location, date, status);
            container.appendChild(card);
        });

        document.getElementById("totalClaims").textContent = claims.length;
        document.getElementById("pendingClaims").textContent = pending;
        document.getElementById("resolvedClaims").textContent = resolved;

    } catch (error) {
        container.textContent = "Cannot connect to the server.";
        console.error(error);
    }
}

loadClaims();
