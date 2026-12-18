const container = document.getElementById("claimsContainer");

async function loadClaims() {
    const userId = sessionStorage.getItem("user_id");

    if (!userId) {
        container.textContent = "Please log in to view your claims."; 
        return;
    }

    try {
        const response = await fetch(
            `https://mfoundit.onrender.com/claims/${userId}`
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
                photo.src = claim.image.startsWith("http")
                    ? claim.image
                    : `https://mfoundit.onrender.com/${claim.image}`;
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

           // REPORTER CONTACT DETAILS
const contactHeading = document.createElement("h4");
contactHeading.textContent = claim.status === "approved"
    ? "Reporter Contact Details"
    : "Reporter Contact Details (shown after your claim is approved)";

const reporterName = document.createElement("p");
reporterName.textContent =
    "Name: " + (claim.reporter_name || (claim.status === "approved" ? "Not available" : "Hidden until approved"));

const reporterPhone = document.createElement("p");
reporterPhone.textContent =
    "Phone: " + (claim.reporter_phone || (claim.status === "approved" ? "Not available" : "Hidden until approved"));

const reporterEmail = document.createElement("p");
reporterEmail.textContent =
    "Email: " + (claim.reporter_email || (claim.status === "approved" ? "Not available" : "Hidden until approved"));

// ADD CLAIM DETAILS
card.append(
    title,
    details,
    location,
    date,
    status,
    contactHeading,
    reporterName,
    reporterPhone,
    reporterEmail
);

// CLAIM STATUS TIMELINE
const timelineHeading = document.createElement("h4");
timelineHeading.textContent = "Claim Status Timeline";
card.appendChild(timelineHeading);

const timeline = document.createElement("div");
timeline.className = "claim-timeline";

if (claim.history && claim.history.length > 0) {
    claim.history.forEach(entry => {
        const event = document.createElement("div");
        event.className = "timeline-event";

        const eventStatus = document.createElement("strong");
        eventStatus.textContent = entry.status.toUpperCase();

        const eventDescription = document.createElement("p");
        eventDescription.textContent = entry.description || "";

        const eventDate = document.createElement("small");
        eventDate.textContent = entry.created_at
            ? new Date(entry.created_at).toLocaleString("en-IN")
            : "";

        event.append(eventStatus, eventDescription, eventDate);
        timeline.appendChild(event);
    });
} else {
    timeline.textContent = "No timeline updates available.";
}

card.appendChild(timeline);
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
