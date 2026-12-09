
const forgotForm = document.getElementById("forgotForm");
const resetForm = document.getElementById("resetForm");
const resetSection = document.getElementById("resetSection");
const message = document.getElementById("resetMessage");

let userEmail = "";

forgotForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    userEmail = document.getElementById("email").value.trim();

    message.textContent = "Sending verification code...";

    try {
        const response = await fetch("http://127.0.0.1:5000/forgot-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: userEmail })
        });

        const result = await response.json();

        if (response.ok) {
            message.textContent = result.message;
            resetSection.style.display = "block";
        } else {
            message.textContent = result.error || "Unable to send code.";
        }
    } catch (error) {
        message.textContent = "Cannot connect to server.";
    }
});

resetForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const code = document.getElementById("code").value.trim();
    const newPassword = document.getElementById("newPassword").value;

    try {
        const response = await fetch("http://127.0.0.1:5000/reset-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                email: userEmail,
                code: code,
                new_password: newPassword
            })
        });

        const result = await response.json();
        message.textContent = result.message || result.error;

        if (response.ok) {
            forgotForm.style.display = "none";
            resetForm.style.display = "none";
            setTimeout(() => {
                window.location.href = "login.html";
            }, 2000);
        }
    } catch (error) {
        message.textContent = "Cannot connect to server.";
    }
});
