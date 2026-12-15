// CONNECT FOUNDIT TO FLASK BACKEND
const API = "https://mfoundit.onrender.com";

async function checkBackend() {
    try {
        const response = await fetch(API);
        const data = await response.json();
        console.log("Backend:", data);
    } catch (error) {
        console.log("Backend connection failed:", error);
    }
}

checkBackend();


// LOGIN CHECK FOR REPORT BUTTONS
function goToReport(page) {
    const userId = sessionStorage.getItem("user_id");

    if (!userId) {
        sessionStorage.setItem("redirectAfterLogin", page);
        window.location.href = "login.html";
    } else {
        window.location.href = page;
    }
}


// INTERACTIVE CAMPUS MAP

let currentCampusLocation = "Academic Block";

const locationAliases = {
    "Academic Block": "Main Building",
    "Computer Labs": "Laboratories",
    "Parking Area": "Parking"
};


async function selectCampusLocation(location) {
    currentCampusLocation = location;

    document.getElementById("selectedLocation").textContent = location;

    document.querySelectorAll(".map-building").forEach(button => {
        button.classList.remove("active");
    });

    const selectedButton =
        [...document.querySelectorAll(".map-building")]
        .find(button =>
            button.textContent.includes(location.toUpperCase())
        );

    if (selectedButton) {
        selectedButton.classList.add("active");
    }

    try {
        const response = await fetch(`${API}/items`);

        if (!response.ok) {
            throw new Error("Could not load reports");
        }

        const items = await response.json();

        const storedLocation =
            locationAliases[location] || location;

        const count = items.filter(item =>
            item.location?.toLowerCase() ===
            storedLocation.toLowerCase()
        ).length;

        document.getElementById("locationCount").textContent =
            `${count} ${count === 1 ? "report" : "reports"} here`;

        document.getElementById("locationEmpty").textContent =
            count === 0
                ? "No reports in this area yet."
                : `${count} reports found in this area.`;

    } catch (error) {
        document.getElementById("locationCount").textContent =
            "Reports unavailable";

        document.getElementById("locationEmpty").textContent =
            "Unable to load reports. Please check the backend.";
    }
}


// REPORT AT SELECTED LOCATION
function reportAtLocation() {
    const page =
        "report-lost.html?location=" +
        encodeURIComponent(currentCampusLocation);

    goToReport(page);
}


// LOAD CAMPUS MAP
document.addEventListener("DOMContentLoaded", () => {
    if (document.getElementById("selectedLocation")) {
        selectCampusLocation("Academic Block");
    }
});


// CONTACT FORM
const messageForm = document.getElementById("messageForm");

if (messageForm) {
    messageForm.addEventListener("submit", async function(event) {
        event.preventDefault();

        const formData = new FormData(messageForm);
        const data = Object.fromEntries(formData.entries());

        try {
            const response = await fetch(`${API}/contact`, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(data)
            });

            const result = await response.json();

            if (!response.ok) {
                throw new Error(
                    result.error || "Unable to send message"
                );
            }

            document.getElementById("contactSuccess").style.display =
                "block";

            messageForm.reset();

        } catch (error) {
            alert(error.message);
        }
    });
}