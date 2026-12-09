

document.addEventListener("DOMContentLoaded", function () {
    const input = document.getElementById("chatbotInput");
    const send = document.getElementById("chatbotSend");
    const messages = document.getElementById("chatbotMessages");
    const close = document.getElementById("chatbotClose");
    const windowBox = document.getElementById("chatbotWindow");

    if (!input || !send || !messages || !close || !windowBox) {
        console.error("Findy chatbot elements are missing!");
        return;
    }

    close.addEventListener("click", function () {
        windowBox.style.display = "none";
    });

    const topics = [

        ["🔍", "I lost something", "How do I report a lost item?"],
        ["📦", "I found something", "How do I report a found item?"],
        ["🤝", "Claim an item", "How can I claim my item?"],
        ["📋", "Track my claim", "How can I track my claims?"],
        ["✅", "Confirm a return", "How do I confirm an item return?"],
        ["💬", "Contact support", "How can I contact the admin?"]
    ];

    function addMessage(text, type) {
        const message = document.createElement("div");
        message.className = type;
        message.textContent = text;
        messages.appendChild(message);
        messages.scrollTop = messages.scrollHeight;
    }

    function showSuggestions() {
        const container = document.createElement("div");
        container.className = "chatbot-suggestions";

        const heading = document.createElement("p");
        heading.textContent = "✨ What can I help you with?";
        container.appendChild(heading);

        topics.forEach(function (topic) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "suggestion-btn";
            button.textContent = topic[0] + "  " + topic[1];

            button.addEventListener("click", function () {
                container.remove();
                sendMessage(topic[2]);
            });

            container.appendChild(button);
        });

        messages.appendChild(container);
        messages.scrollTop = messages.scrollHeight;
    }

    function getReply(question) {
        const text = question.toLowerCase();

        if (/\b(hi|hello|hey|good morning|good evening)\b/.test(text)) {
            return "Hey there! 👋 Welcome to FOUNDIT! I'm Findy, your campus buddy. What happened? Did you lose something or find something?";
        }

        if (text.includes("lost")) {
            return "Oh no! Let's try to get it back. 💚\n\n1. Log in to your FOUNDIT account.\n2. Open Report Lost.\n3. Add the item's name, category, description and location.\n4. Submit your report.\n\nI'll help you get started!";
        }

        if (text.includes("found")) {
            return "That's kind of you! 💚 You can help someone get their belongings back.\n\nOpen Report Found, enter the item's details and where you found it, then submit the report.";
        }

        if (text.includes("claim")) {
            return "Let's get your item back! 🤝\n\nGo to Browse Items, find the item you recognise and submit a claim with details that help verify ownership. You can check the progress under My Claims.";
        }

        if (text.includes("track") || text.includes("status")) {
            return "No need to keep guessing! 😊 Open My Claims from your dashboard. There you'll find the status of your claims, including pending, approved or rejected.";
        }

        if (text.includes("return") || text.includes("handover")) {
            return "You're almost there! 🎉 Once a claim is approved, coordinate the handover with the other user. Both the finder and owner must confirm the return.";
        }

        if (text.includes("register") || text.includes("account") || text.includes("sign up")) {
            return "Welcome to the FOUNDIT community! 🌿 Select Register, fill in your details and create your student or staff account. Then log in to access your dashboard.";
        }

        if (text.includes("password") || text.includes("login") || text.includes("log in")) {
            return "Having trouble signing in? No worries! 😊 Use your registered email and password. If you've forgotten your password, select Forgot Password on the login page to receive a reset code.";
        }

        if (text.includes("admin") || text.includes("contact") || text.includes("help")) {
            return "Need a human's help? 💬 Visit the Contact section on the FOUNDIT homepage and send us your message. The admin can review it.";
        }

        if (text.includes("qr") || text.includes("location")) {
            return "FOUNDIT uses campus locations to make reports easier to understand. 📍 You can identify places such as the Library, Canteen, Computer Labs and Academic Block when reporting an item.";
        }

        if (text.includes("thank")) {
            return "You're very welcome! 💚 That's what I'm here for. Hope your item finds its way home!";
        }

        if (text.includes("who are you") || text.includes("your name")) {
            return "I'm Findy! 🌿 Your friendly FOUNDIT campus assistant. I can guide you through reports, claims, returns and account support.";
        }

        if (text.includes("what can you do")) {
            return "Quite a few things! 😄 I can guide you through reporting lost or found items, claiming belongings, tracking claims, confirming returns and account support. Pick a topic below!";
        }

        return "Hmm, I don't have a clear answer for that yet. 🤔 I can help with FOUNDIT reports, claims, returns, login and campus locations. Try asking me about one of those!";
    }

    function sendMessage(questionText) {
        const question = (questionText || input.value).trim();
        if (!question) return;

        addMessage(question, "user-message");
        input.value = "";

        const typing = document.createElement("div");
        typing.className = "bot-message typing-indicator";
        typing.textContent = "Findy is thinking...";
        messages.appendChild(typing);
        messages.scrollTop = messages.scrollHeight;

        send.disabled = true;

        setTimeout(function () {
            typing.remove();
            addMessage(getReply(question), "bot-message");
            send.disabled = false;
            input.focus();
        }, 800);
    }

    send.addEventListener("click", function () {
        sendMessage();
    });

    input.addEventListener("keydown", function (event) {
        if (event.key === "Enter") {
            sendMessage();
        }
    });

    messages.innerHTML = "";

    addMessage(
        "Hey there! 👋 I'm Findy, your FOUNDIT campus buddy. Lost something, found something, or need a little help? Let's sort it out together! 💚",
        "bot-message"
    );

    showSuggestions();
});
