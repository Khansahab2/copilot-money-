document.addEventListener('DOMContentLoaded', () => {
    const chatLog = document.getElementById('chat-log');
    const userInput = document.getElementById('user-input');
    const sendButton = document.getElementById('send-button');

    // This is the correct API endpoint based on your code.
    const API_ENDPOINT = 'http://127.0.0.1:8000/ai/chat';
    
    // This array will store the full conversation history.
    let chatHistory = [];

    sendButton.addEventListener('click', sendMessage);
    userInput.addEventListener('keypress', (event) => {
        if (event.key === 'Enter') {
            sendMessage();
        }
    });

    function displayMessage(message, sender) {
        const messageElement = document.createElement('div');
        messageElement.classList.add('message', `${sender}-message`);
        messageElement.textContent = message;
        chatLog.appendChild(messageElement);
        // Scroll to the bottom to see the new message
        chatLog.scrollTop = chatLog.scrollHeight;
    }

    async function sendMessage() {
        const messageText = userInput.value.trim();
        if (messageText === '') return;

        // Display user's message and clear input
        displayMessage(messageText, 'user');
        userInput.value = '';

        // Add user's message to the history
        chatHistory.push({ role: 'user', content: messageText });

        try {
            const response = await fetch(API_ENDPOINT, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                },
                // Send the entire chat history to the backend
                body: JSON.stringify({ messages: chatHistory }),
            });

            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }

            const data = await response.json();
            
            // Get the bot's reply from the 'text' key
            const botReply = data.text; 

            // Display bot's message
            displayMessage(botReply, 'bot');
            
            // Add bot's reply to the history for context in the next turn
            chatHistory.push({ role: 'assistant', content: botReply });

        } catch (error) {
            console.error('Error fetching bot reply:', error);
            displayMessage('Sorry, something went wrong. Check the console for details.', 'bot');
        }
    }
});