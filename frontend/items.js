
const container = document.getElementById("itemsContainer");
const searchInput = document.getElementById("searchInput");
const filterType = document.getElementById("filterType");

let allItems = [];

// Get selected campus location from URL
const params = new URLSearchParams(window.location.search);
const selectedLocation = params.get("location");

const locationAliases = {
    "Academic Block": "Main Building",
    "Computer Labs": "Laboratories",
    "Parking Area": "Parking"
};

// Load items from Flask backend
async function loadItems() {
    try {
        const response = await fetch("http://127.0.0.1:5000/items");

        if (!response.ok) {
            throw new Error("Unable to fetch items");
        }

        allItems = await response.json();
        filterItems();

    } catch (error) {
        container.innerHTML =
            "<p>Unable to load items. Check the server.</p>";
    }
}

// Display item cards
function displayItems(items) {
    container.innerHTML = "";

    if (items.length === 0) {
        container.innerHTML = "<p>No items reported at this location yet.</p>";
        return;
    }

    items.forEach(item => {
        const card = document.createElement("div");
        card.className = "dashboard-card";

        const title = document.createElement("h2");
        title.textContent = item.item_name;

        const type = document.createElement("p");
        type.textContent = "Type: " + item.item_type.toUpperCase();

        const description = document.createElement("p");
        description.textContent = item.description;

        const category = document.createElement("p");
        category.textContent = "Category: " + item.category;

        const location = document.createElement("p");
        location.textContent = "Location: " + item.location;

        const status = document.createElement("p");
        status.textContent = "Status: " + item.status;

        card.append(
            title,
            type,
            description,
            category,
            location,
            status
        );
        // FIND POSSIBLE MATCHES
const matchButton = document.createElement("button");
matchButton.textContent = "Find Possible Matches";

const matchResults = document.createElement("div");

matchButton.addEventListener("click", async function() {
    matchResults.innerHTML = "<p>Searching for matches...</p>";

    try {
        const response = await fetch(
            `http://127.0.0.1:5000/items/matches/${item.item_id}`
        );

        const matches = await response.json();

        matchResults.innerHTML = "";

        if (!response.ok || matches.length === 0) {
            matchResults.textContent = "No possible matches found.";
            return;
        }

        const heading = document.createElement("h3");
        heading.textContent = "Possible Matches";
        matchResults.appendChild(heading);

        matches.forEach(match => {
            const result = document.createElement("p");
            result.textContent =
                match.item_name + " — " +
                match.location + " (Match score: " +
                match.match_score + ")";
            matchResults.appendChild(result);
        });

    } catch (error) {
        matchResults.textContent = "Unable to find matches.";
    }
});

card.append(matchButton, matchResults);

        // Claim button for available found items
        if (item.item_type === "found" && item.status === "reported") {
            const claimButton = document.createElement("button");
            claimButton.textContent = "Claim This Item";

            claimButton.addEventListener("click", function() {
                const details = prompt(
                    "Describe identifying details to prove this item belongs to you:"
                );

                if (details && details.trim()) {
                    submitClaim(item.item_id, details.trim());
                }
            });

            card.appendChild(claimButton);
        }

        // Display item image
        if (item.image) {
            const photo = document.createElement("img");

            photo.src = "http://127.0.0.1:5000/" + item.image;
            photo.alt = item.item_name;
            photo.style.width = "100%";
            photo.style.maxHeight = "200px";
            photo.style.objectFit = "cover";

            card.appendChild(photo);
        }

        container.appendChild(card);
    });
}

// Search, type and campus location filtering
function filterItems() {
    const search = searchInput.value.toLowerCase();
    const type = filterType.value;

    const actualLocation =
        locationAliases[selectedLocation] || selectedLocation;

    const filtered = allItems.filter(item =>
        (
            item.item_name.toLowerCase().includes(search) ||
            item.category.toLowerCase().includes(search) ||
            item.location.toLowerCase().includes(search)
        ) &&
        (type === "all" || item.item_type === type) &&
        (
            !actualLocation ||
            item.location.toLowerCase() === actualLocation.toLowerCase()
        )
    );

    displayItems(filtered);
}

// Search and filter events
searchInput.addEventListener("input", filterItems);
filterType.addEventListener("change", filterItems);

// Submit claim to backend
async function submitClaim(itemId, details) {
    const userId = sessionStorage.getItem("user_id");

    if (!userId) {
        alert("Please log in first.");
        return;
    }

    try {
        const response = await fetch("http://127.0.0.1:5000/claims", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                item_id: itemId,
                user_id: userId,
                claim_details: details
            })
        });

        const result = await response.json();
        alert(result.message || result.error);

    } catch (error) {
        alert("Cannot connect to the server.");
    }
}

// Start loading items
loadItems();
