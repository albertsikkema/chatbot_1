# Telegram Bot Troubleshooting: "chat not found"

## Your Error
```
Telegram error 400: {"ok":false,"error_code":400,"description":"Bad Request: chat not found"}
```

## Root Cause
The bot doesn't have an active conversation with the chat ID you configured.

---

## Quick Fix (Step-by-Step)

### Step 1: Verify Your Bot Token
```bash
# Replace YOUR_BOT_TOKEN with your actual token
curl https://api.telegram.org/botYOUR_BOT_TOKEN/getMe
```

**Expected response:**
```json
{
  "ok": true,
  "result": {
    "id": 123456789,
    "is_bot": true,
    "first_name": "Your Bot Name",
    "username": "your_bot"
  }
}
```

❌ If you get an error here, your bot token is invalid.

---

### Step 2: Start a Conversation with Your Bot

1. **Open Telegram**
2. **Search for your bot** by its username (e.g., `@myapp_admin_bot`)
3. **Click "Start"** - This is critical! The bot can't message you until you start the conversation
4. **Send any message** (e.g., "hello")

---

### Step 3: Get Your Chat ID

```bash
# Replace YOUR_BOT_TOKEN with your actual token
curl https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates
```

**Example response:**
```json
{
  "ok": true,
  "result": [
    {
      "update_id": 123456789,
      "message": {
        "message_id": 1,
        "from": {
          "id": 987654321,
          "is_bot": false,
          "first_name": "Your Name"
        },
        "chat": {
          "id": 987654321,    ← THIS IS YOUR CHAT ID
          "first_name": "Your Name",
          "type": "private"
        },
        "date": 1705766400,
        "text": "hello"
      }
    }
  ]
}
```

**What you need:**
- Find `"chat": { "id": 987654321 }`
- Copy the number (987654321 in this example)

---

### Step 4: Update Your .env

```bash
# Open your .env file
nano .env

# Or
vim .env
```

**Set the correct chat ID:**
```bash
TELEGRAM_BOT_TOKEN=123456789:ABCdefGHI...   # Your token
TELEGRAM_CHAT_ID=987654321                   # The number from getUpdates
TELEGRAM_PROVIDER=auto
```

**Important:** Don't use quotes around the chat ID!

---

### Step 5: Restart Your Application

```bash
# Stop the running app (Ctrl+C)

# Restart
make run
```

**Check the logs for:**
```
INFO: Telegram queue started with bot provider
```

---

### Step 6: Test

Trigger a notification (e.g., create a user) and check Telegram.

---

## Common Mistakes

### ❌ Mistake 1: Didn't Click "Start"
**Solution:** Go to your bot in Telegram and click the "Start" button.

### ❌ Mistake 2: Wrong Chat ID Format
```bash
# WRONG - Has quotes
TELEGRAM_CHAT_ID="987654321"

# WRONG - Negative when it should be positive
TELEGRAM_CHAT_ID=-987654321

# CORRECT
TELEGRAM_CHAT_ID=987654321
```

### ❌ Mistake 3: Chat ID from Another User
- The chat ID must be YOUR chat with the bot
- Each user has a different chat ID
- Don't copy chat IDs from documentation/examples

### ❌ Mistake 4: Using Group Chat ID Without Adding Bot
If using a group:
1. Create the group
2. Add your bot to the group (search for @your_bot_username)
3. Send a message in the group
4. Get the chat ID (it will be negative, like -1001234567890)

---

## Debug Commands

### Check if getUpdates is Empty

If `getUpdates` returns empty results:
```json
{
  "ok": true,
  "result": []
}
```

**This means:** The bot hasn't received any messages yet.

**Solution:**
1. Find your bot in Telegram
2. Click "Start" (creates the conversation)
3. Send a message
4. Try getUpdates again

---

### Test Sending a Message Manually

```bash
# Replace values with your actual token and chat ID
curl -X POST https://api.telegram.org/botYOUR_BOT_TOKEN/sendMessage \
  -H "Content-Type: application/json" \
  -d '{
    "chat_id": 987654321,
    "text": "Test message"
  }'
```

**If this works:** Your configuration is correct!

**If this fails with "chat not found":** You haven't started the conversation yet.

---

## Visual Checklist

- [ ] Opened Telegram app
- [ ] Searched for bot username (e.g., @myapp_admin_bot)
- [ ] Clicked "Start" button in the bot chat
- [ ] Sent at least one message to the bot
- [ ] Ran getUpdates and found chat ID
- [ ] Updated .env with the correct chat ID (no quotes)
- [ ] Restarted the application
- [ ] Verified logs show "Telegram queue started with bot provider"

---

## Still Not Working?

### Option 1: Use Console Mode for Now
```bash
# In your .env
TELEGRAM_PROVIDER=console
```

This will log messages to the console instead of sending to Telegram.

### Option 2: Share Debug Info

Run these commands and share the output:

```bash
# 1. Check bot info (replace YOUR_BOT_TOKEN)
curl https://api.telegram.org/botYOUR_BOT_TOKEN/getMe

# 2. Check updates (replace YOUR_BOT_TOKEN)
curl https://api.telegram.org/botYOUR_BOT_TOKEN/getUpdates

# 3. Check your .env (without revealing token)
grep TELEGRAM .env | sed 's/:.*/:<REDACTED>/'
```

Expected output format:
```
TELEGRAM_BOT_TOKEN:<REDACTED>
TELEGRAM_CHAT_ID:987654321
TELEGRAM_PROVIDER:auto
```

---

## Need Help?

See the full setup guide: `thoughts/deployment_guides/telegram-setup.md`
