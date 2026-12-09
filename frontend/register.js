const form = document.getElementById("registerForm");
const message = document.getElementById("message");

form.addEventListener("submit", async function(event) {
    event.preventDefault();

    const userData = {
        name: document.getElementById("name").value.trim(),
        email: document.getElementById("email").value.trim(),
        student_id: document.getElementById("studentId").value.trim(),
        role: document.getElementById("role").value,
        password: document.getElementById("password").value
    };

    try {
        const response = await fetch("http://127.0.0.1:5000/register", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(userData)
        });

        const result = await response.json();
        if (response.ok) {
    message.textContent = result.message;
    
    window.location.href = "login.html";
} else {
    message.textContent = result.error || "Registration failed.";
}

    } catch (error) {
        message.textContent = "Cannot connect to the server.";
    }
});