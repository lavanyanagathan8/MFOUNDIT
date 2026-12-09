const form = document.getElementById("foundForm");
const message = document.getElementById("message");
// AUTO-SELECT CAMPUS LOCATION FROM QR CODE
const params = new URLSearchParams(window.location.search);
const selectedLocation = params.get("location");
const locationDropdown = document.getElementById("location");

if (selectedLocation) {
    const optionExists = Array.from(locationDropdown.options)
        .some(option => option.value === selectedLocation || option.text === selectedLocation);

    if (optionExists) {
        locationDropdown.value = selectedLocation;
    }
}

form.addEventListener("submit", async function(event) {
    event.preventDefault();

    const formData = new FormData();

    formData.append("user_id", sessionStorage.getItem("user_id"));
    formData.append("item_name", document.getElementById("itemName").value);
    formData.append("description", document.getElementById("description").value);
    formData.append("category", document.getElementById("category").value);
    formData.append("location", document.getElementById("location").value);
    formData.append("item_date", document.getElementById("itemDate").value);

    const photo = document.getElementById("photo").files[0];

    if (photo) {
        formData.append("image", photo);
    }

    try {
        const response = await fetch("http://127.0.0.1:5000/items/found", {
            method: "POST",
            body: formData
        });

        const result = await response.json();

        if (response.ok) {
            message.textContent = "Found item reported successfully!";
            form.reset();
        } else {
            message.textContent = result.error || "Unable to submit report.";
        }

    } catch (error) {
        message.textContent = "Cannot connect to the server.";
        console.error(error);
    }
});