const form = document.getElementById("foundForm");
const message = document.getElementById("message");
const submitBtn = form.querySelector("button[type='submit']");

// AUTO-SELECT CAMPUS LOCATION FROM QR CODE
const params = new URLSearchParams(window.location.search);
const selectedLocation = params.get("location");
const locationDropdown = document.getElementById("location");

if (selectedLocation) {
    const optionExists = Array.from(locationDropdown.options)
        .some(option =>
            option.value === selectedLocation ||
            option.text === selectedLocation
        );

    if (optionExists) {
        locationDropdown.value = selectedLocation;
    }
}

form.addEventListener("submit", async function(event) {
    event.preventDefault();

    submitBtn.disabled = true;
    message.textContent = "Submitting...";

    const formData = new FormData();

    formData.append("user_id", sessionStorage.getItem("user_id"));
    formData.append("item_name", document.getElementById("itemName").value);
    formData.append("description", document.getElementById("description").value);
    formData.append("category", document.getElementById("category").value);
    formData.append("location", document.getElementById("location").value);
    formData.append("item_date", document.getElementById("itemDate").value);

    // REPORTER CONTACT DETAILS
    formData.append("reporter_name", document.getElementById("reporterName").value);
    formData.append("reporter_phone", document.getElementById("reporterPhone").value);
    formData.append("reporter_email", document.getElementById("reporterEmail").value);

    const photo = document.getElementById("photo").files[0];

    if (photo) {
        formData.append("image", photo);
    }

    try {
        const response = await fetch("https://mfoundit.onrender.com/items/found", {
            method: "POST",
            body: formData
        });

        const result = await response.json();

        if (response.ok) {
            message.textContent = "Found item reported successfully!";
            form.reset();

        } else if (response.status === 409 && result.duplicate_found) {

            let warning = result.message;

            if (result.duplicates && result.duplicates.length > 0) {
                warning += "\n\nSimilar reports already exist:";

                result.duplicates.forEach(item => {
                    warning += `\n• ${item.item_name} - ${item.location}`;
                });
            }

            message.textContent = warning;

        } else {
            message.textContent = result.error || "Unable to submit report.";
        }

    } catch (error) {
        message.textContent = "Cannot connect to the server.";
        console.error(error);

    } finally {
        submitBtn.disabled = false;
    }
});
