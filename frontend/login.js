const form = document.getElementById("loginForm");
const message = document.getElementById("message");

form.addEventListener("submit", async function(event) {
    event.preventDefault();

    const userData = {
        email: document.getElementById("email").value.trim(),
        password: document.getElementById("password").value
    };

    try {
        const response = await fetch("http://127.0.0.1:5000/login", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify(userData)
        });

        const result = await response.json();
        console.log("LOGIN ROLE:", result.role);

        if (response.ok) {
              sessionStorage.setItem("user_id", result.user_id);
    sessionStorage.setItem("user_name", result.name);
    sessionStorage.setItem("user_role", result.role);

    if (result.role.toLowerCase() === "admin") {
    window.location.replace("admin.html");
} else {
    window.location.replace("dashboard.html");
}
        } else {
            message.textContent = result.error || "Login failed.";
        }

    } catch (error) {
        message.textContent = "Cannot connect to the server.";
        console.error(error);
    }
});