# AI Assistant Module for OpenEMR

PHP module that adds an AI Assistant tab to every patient chart in OpenEMR. The tab provides a chat interface that connects to a standalone Python agent for clinical intelligence queries (drug interactions, allergy conflicts, condition contraindications).

## Requirements

- OpenEMR 7.0.4+
- AI Agent running and accessible (see [root README](../README.md))

## Installation

### 1. Copy into OpenEMR

Copy this directory into your OpenEMR custom modules path:

```bash
cp -r oe-module-ai-assistant/ <openemr-root>/interface/modules/custom_modules/
```

For Docker deployments, you can bind-mount it instead:

```yaml
volumes:
  - ./oe-module-ai-assistant:/var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant
```

### 2. Enable the Module

1. Log in to OpenEMR as admin
2. Go to **Admin > System > Modules**
3. Find **AI Assistant** in the list
4. Click **Install**, then **Enable**

### 3. Configure the Agent URL

After enabling the module, set the **Agent URL** in the module configuration to point to the running AI agent.

**Examples for different deployments:**

| Setup | Agent URL |
|-------|-----------|
| Agent on same host | `http://localhost:8000` |
| Docker Compose (same network) | `http://ai-agent:8000` |
| OpenEMR in Docker, agent on host machine | `http://host.docker.internal:8000` |
| Agent on a remote server | `http://agent-host.example.com:8000` |

## How It Works

The module:
- Hooks into OpenEMR's patient page layout to inject the AI Assistant tab
- Serves a chat interface with streaming responses
- Proxies all requests from the browser to the AI agent's `/api/chat` endpoint
- No modifications to OpenEMR core — installs and uninstalls cleanly

## File Structure

```
oe-module-ai-assistant/
├── openemr.bootstrap.php   Module entry point
├── public/
│   ├── assets/
│   │   ├── js/chat.js      Chat UI logic + streaming
│   │   └── css/chat.css    Chat styling
│   └── ai_assistant.php    Main page served in the tab
├── src/
│   └── Bootstrap.php       Event listeners and module registration
└── templates/
    └── ai_assistant.html.twig   Twig template for the chat UI
```
