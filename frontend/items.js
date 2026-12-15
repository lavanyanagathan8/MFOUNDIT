const container = document.getElementById("itemsContainer");
const searchInput = document.getElementById("searchInput");
const filterType = document.getElementById("filterType");

const API = "https://mfoundit.onrender.com";

let allItems = [];

const params = new URLSearchParams(window.location.search);
const selectedLocation = params.get("location");

const locationAliases = {
    "Academic Block": "Main Building",
    "Computer Labs": "Laboratories",
    "Parking Area": "Parking"
};

// Show message inside the claimed item card
function showClaimMessage(message, type, card) {
    let messageBox = card.querySelector(".claim-message");

    if (!messageBox) {
        messageBox = document.createElement("p");
        messageBox.className = "claim-message";
        card.appendChild(messageBox);
    }

    messageBox.textContent = message;
    messageBox.style.padding = "10px";
    messageBox.style.marginTop = "10px";
    messageBox.style.borderRadius = "8px";

    if (type === "success") {
        messageBox.style.background = "#e1f5e8";
        messageBox.style.color = "#176b3a";
    } else {
        messageBox.style.background = "#fde8e8";
        messageBox.style.color = "#a32222";
    }
}

// Load items
async function loadItems() {
    try {
        const response = await fetch(`${API}/items`);

        if (!response.ok) {
            throw new Error("Unable to fetch items");
        }
        allItems = await response.json();
        filterItems();

    } catch (error) {
        container.textContent = "Unable to load items. Check the server.";
        console.error(error);
    }
}

// Display items
function displayItems(items) {
    container.innerHTML = "";

    if (items.length === 0) {
        container.textContent = "No items found.";
        return;
    }

    const userId = sessionStorage.getItem("user_id");

    items.forEach(item => {
        const card = document.createElement("div");
        card.className = "dashboard-card";

        const title = document.createElement("h2");
        title.textContent = item.item_name;

        const type = document.createElement("p");
        type.textContent = "Type: " + item.item_type.toUpperCase();

        const description = document.createElement("p");
        description.textContent = item.description || "";

        const category = document.createElement("p");
        category.textContent = "Category: " + item.category;

        const location = document.createElement("p");
        location.textContent = "Location: " + item.location;

        const status = document.createElement("p");
        status.textContent = "Status: " + item.status;

        card.append(title, type, description, category, location, status);

        // Claim found items
        if (
            item.item_type === "found" &&
            item.status === "reported" &&
            String(item.user_id) !== String(userId)
        ) {
            const claimButton = document.createElement("button");
            claimButton.textContent = "Claim This Item";

            claimButton.addEventListener("click", () => {
                claimButton.style.display = "none";

                const claimForm = document.createElement("div");
                claimForm.className = "claim-form";

                const heading = document.createElement("h4");
                heading.textContent = "Claim Item";

                const nameInput = document.createElement("input");
                nameInput.placeholder = "Your full name";

                const phoneInput = document.createElement("input");
                phoneInput.type = "tel";
                phoneInput.placeholder = "Your phone number";

                const emailInput = document.createElement("input");
                emailInput.type = "email";
                emailInput.placeholder = "Your email address";

                const textarea = document.createElement("textarea");
                textarea.placeholder = "Enter details to prove ownership...";

                const submitButton = document.createElement("button");
                submitButton.textContent = "Submit Claim";

                const cancelButton = document.createElement("button");
                cancelButton.textContent = "Cancel";
                cancelButton.type = "button";

                cancelButton.addEventListener("click", () => {
                    claimForm.remove();
                    claimButton.style.display = "";
                });

                submitButton.addEventListener("click", async () => {
                    const name = nameInput.value.trim();
                    const phone = phoneInput.value.trim();
                    const email = emailInput.value.trim();
                    const details = textarea.value.trim();

                    if (!name || !phone || !email || !details) {
                        showClaimMessage(
                            "Please fill all fields.",
                            "error",
                            card
                        );
                        return;
                    }

                    submitButton.disabled = true;
                    submitButton.textContent = "Submitting...";

                    await submitClaim(
                        item.item_id,
                        details,
                        name,
                        phone,
                        email,
                        card
                    );

                    submitButton.disabled = false;
                    submitButton.textContent = "Submit Claim";
                });

                claimForm.append(
                    heading,
                    nameInput,
                    phoneInput,
                    emailInput,
                    textarea,
                    submitButton,
                    cancelButton
                );

                card.appendChild(claimForm);
            });

            card.appendChild(claimButton);
        }

        // Find Possible Matches
        const matchButton = document.createElement("button");
        matchButton.textContent = "Find Possible Matches";

        const matchResults = document.createElement("div");

        matchButton.addEventListener("click", async () => {
            matchResults.textContent = "Searching for matches...";

            try {
                const response = await fetch(
                    `${API}/items/matches/${item.item_id}`
                );

                const matches = await response.json();
                matchResults.innerHTML = "";

                if (
                    !response.ok ||
                    !Array.isArray(matches) ||
                    matches.length === 0
                ) {
                    matchResults.textContent = "No possible matches found.";
                    return;
                }

                const heading = document.createElement("h3");
                heading.textContent = "Possible Matches";
                matchResults.appendChild(heading);

                matches.forEach(match => {
                    const result = document.createElement("p");
                    result.textContent =
                        `${match.item_name} — ${match.location}`;
                    matchResults.appendChild(result);
                });

            } catch (error) {
                matchResults.textContent = "Unable to find matches.";
            }
        });

        card.append(matchButton, matchResults);

        // Item image
        if (item.image) {
            const photo = document.createElement("img");
            photo.src = `${API}/${item.image}`;
            photo.alt = item.item_name;
            photo.style.width = "100%";
            photo.style.maxHeight = "200px";
            photo.style.objectFit = "cover";
            card.appendChild(photo);
        }

        container.appendChild(card);
    });
}

// Search and filters
function filterItems() {
    const search = searchInput.value.toLowerCase();
    const type = filterType.value;

    const actualLocation =
        locationAliases[selectedLocation] || selectedLocation;

    const filtered = allItems.filter(item =>
        (
            (item.item_name || "").toLowerCase().includes(search) ||
            (item.category || "").toLowerCase().includes(search) ||
            (item.location || "").toLowerCase().includes(search)
        ) &&
        (type === "all" || item.item_type === type) &&
        (
            !actualLocation ||
            (item.location || "").toLowerCase() ===
            actualLocation.toLowerCase()
        )
    );

    displayItems(filtered);
}

searchInput.addEventListener("input", filterItems);
filterType.addEventListener("change", filterItems);

// Submit claim
async function submitClaim(itemId, details, name, phone, email, card) {
    const userId = sessionStorage.getItem("user_id");

    if (!userId) {
        showClaimMessage("Please log in first.", "error", card);
        return;
    }

    try {
        const response = await fetch(`${API}/claims`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                item_id: itemId,
                user_id: userId,
                claim_details: details,
                claimant_name: name,
                claimant_phone: phone,
                claimant_email: email
            })
        });

        const result = await response.json();

        if (!response.ok) {
            showClaimMessage(
                result.error || "Claim submission failed.",
                "error",
                card
            );
            return;
        }

        showClaimMessage(
            result.message || "Claim submitted successfully!",
            "success",
            card
        );

    } catch (error) {
        console.error(error);

        showClaimMessage(
            "Cannot connect to the server.",
            "error",
            card
        );
    }
}

// Start
loadItems();