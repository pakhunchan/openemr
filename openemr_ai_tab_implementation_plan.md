# OpenEMR AI Tab — Step-by-Step Implementation Plan

## Context

Build the AI Assistant as a card on OpenEMR's patient summary page, using their custom module system. Each step is small and independently testable. The module lives at `oe-module-ai-assistant/` in the repo root and is volume-mounted into OpenEMR's `custom_modules/` directory during development.

---

## Step 0: Docker Volume Mount

**Goal:** Make OpenEMR's module loader see our module directory.

**Do:**
- Add a volume mount to the OpenEMR service in `openemr/docker/development-easy/docker-compose.yml` (or create an override file):
  ```yaml
  volumes:
    - ../../../../oe-module-ai-assistant:/var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant
  ```
- Restart OpenEMR container

**Test:**
- `docker compose exec openemr ls /var/www/localhost/htdocs/openemr/interface/modules/custom_modules/` → should list `oe-module-ai-assistant`

---

## Step 1: Bare Module Skeleton (Registration)

**Goal:** OpenEMR discovers the module in Admin → Modules.

**Create these 5 files in `oe-module-ai-assistant/`:**

### `composer.json`
```json
{
    "name": "openemr/oe-module-ai-assistant",
    "description": "AI-powered medication safety assistant for OpenEMR",
    "type": "openemr-module",
    "license": "GPL-3.0-or-later",
    "require": {
        "php": ">=8.1"
    },
    "autoload": {
        "psr-4": {
            "OpenEMR\\Modules\\AiAssistant\\": "src/"
        }
    },
    "extra": {
        "openemr": {
            "type": "custom-module",
            "directory": "oe-module-ai-assistant"
        }
    }
}
```

### `version.php`
```php
<?php
$v_major = '0';
$v_minor = '1';
$v_patch = '0';
$v_tag   = '';
$v_database = 0;
```

### `openemr.bootstrap.php`
```php
<?php
// Minimal bootstrap — just register namespace and subscribe to events
use OpenEMR\Core\ModulesClassLoader;
use OpenEMR\Modules\AiAssistant\Bootstrap;

$classLoader->registerNamespaceIfNotExists(
    'OpenEMR\\Modules\\AiAssistant\\',
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);

$bootstrap = new Bootstrap($eventDispatcher);
$bootstrap->subscribeToEvents();
```

### `src/Bootstrap.php`
```php
<?php
namespace OpenEMR\Modules\AiAssistant;

use Symfony\Component\EventDispatcher\EventDispatcherInterface;

class Bootstrap
{
    public function __construct(
        private readonly EventDispatcherInterface $eventDispatcher
    ) {}

    public function subscribeToEvents(): void
    {
        // Empty for now — just proving the module loads without errors
    }
}
```

### `ModuleManagerListener.php`
```php
<?php
namespace OpenEMR\Modules\AiAssistant;

use OpenEMR\Core\AbstractModuleActionListener;

class ModuleManagerListener extends AbstractModuleActionListener
{
    public function __construct()
    {
        parent::__construct();
    }

    public function moduleManagerAction($methodName, $modId, string $currentActionStatus = 'Success'): string
    {
        if (method_exists(self::class, $methodName)) {
            return self::$methodName($modId, $currentActionStatus);
        }
        return $currentActionStatus;
    }

    public static function getModuleNamespace(): string
    {
        return 'OpenEMR\\Modules\\AiAssistant\\';
    }

    public static function initListenerSelf(): ModuleManagerListener
    {
        return new self();
    }

    private function install($modId, $currentActionStatus): string
    {
        return $currentActionStatus;
    }

    private function enable($modId, $currentActionStatus): string
    {
        return $currentActionStatus;
    }

    private function disable($modId, $currentActionStatus): string
    {
        return $currentActionStatus;
    }
}
```

### `moduleConfig.php`
```php
<?php
require_once dirname(__FILE__, 4) . '/globals.php';

use OpenEMR\Core\ModulesClassLoader;

$classLoader = new ModulesClassLoader($GLOBALS['fileroot']);
$classLoader->registerNamespaceIfNotExists(
    "OpenEMR\\Modules\\AiAssistant\\",
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);

$module_config = 1;
echo "<h3>AI Assistant — Configuration</h3><p>Module loaded successfully.</p>";
exit;
```

**Test:**
1. Navigate to https://localhost:9300 → Admin → Modules → Manage Modules
2. Click "Register" for unregistered modules — `oe-module-ai-assistant` should appear
3. Click "Install" → should succeed
4. Click "Enable" → should succeed
5. Click the config gear icon → should show "Module loaded successfully."

---

## Step 2: Add a Menu Item

**Goal:** Verify the event system is working by adding a visible menu entry.

**Edit `src/Bootstrap.php`** — add menu event subscription:

```php
use OpenEMR\Menu\MenuEvent;

public function subscribeToEvents(): void
{
    $this->eventDispatcher->addListener(MenuEvent::MENU_UPDATE, $this->addMenuItem(...));
}

public function addMenuItem(MenuEvent $event): MenuEvent
{
    $menu = $event->getMenu();
    foreach ($menu as $item) {
        if ($item->menu_id === 'patimg') {  // "Patient" top-level menu
            $menuItem = new \stdClass();
            $menuItem->requirement = 0;
            $menuItem->target = 'pat0';
            $menuItem->menu_id = 'ai_assistant';
            $menuItem->label = xlt("AI Assistant");
            $menuItem->url = "/interface/modules/custom_modules/oe-module-ai-assistant/public/index.php";
            $menuItem->children = [];
            $menuItem->acl_req = ["patients", "demo"];
            $menuItem->global_req = [];
            $item->children[] = $menuItem;
            break;
        }
    }
    $event->setMenu($menu);
    return $event;
}
```

**Create `public/index.php`:**
```php
<?php
require_once dirname(__FILE__, 5) . '/globals.php';
echo "<h2>AI Assistant</h2><p>Menu route is working.</p>";
```

**Test:**
1. Reload OpenEMR (may need to clear cache or restart container)
2. Top nav → "Patient" menu → should show "AI Assistant" submenu item
3. Click it → should see "Menu route is working."

---

## Step 3: Add a Static Card to Patient Summary

**Goal:** A card labeled "AI Assistant" appears on the patient demographics page.

**Edit `src/Bootstrap.php`** — add SectionEvent subscription:

```php
use OpenEMR\Events\Patient\Summary\Card\SectionEvent;

public function subscribeToEvents(): void
{
    $this->eventDispatcher->addListener(MenuEvent::MENU_UPDATE, $this->addMenuItem(...));
    $this->eventDispatcher->addListener(SectionEvent::EVENT_HANDLE, $this->addAiCard(...));
}

public function addAiCard(SectionEvent $event): SectionEvent
{
    if ($event->getSection() !== 'secondary') {
        return $event;
    }

    $card = new \OpenEMR\Events\Patient\Summary\Card\CardModel([
        'title' => xl('AI Assistant'),
        'identifier' => 'ai_assistant',
        'acl' => ['patients', 'demo'],
        'initiallyCollapsed' => false,
        'collapse' => true,
        'add' => false,
        'edit' => false,
        'templateFile' => 'patient/card/card_base.html.twig',
        'templateVariables' => [],
    ]);

    $event->addCard($card);
    return $event;
}
```

**Test:**
1. Navigate to a patient → Patient Summary (demographics page)
2. Scroll down to secondary section → should see an "AI Assistant" card
3. Card should be collapsible (click title to toggle)
4. Content will be empty — that's expected

---

## Step 4: Card with Custom HTML Content

**Goal:** The AI Assistant card shows a chat input box and send button.

**Edit `src/Bootstrap.php`** — add custom HTML to the card:

```php
public function addAiCard(SectionEvent $event): SectionEvent
{
    if ($event->getSection() !== 'secondary') {
        return $event;
    }

    $card = new \OpenEMR\Events\Patient\Summary\Card\CardModel([
        'title' => xl('AI Assistant'),
        'identifier' => 'ai_assistant',
        'acl' => ['patients', 'demo'],
        'initiallyCollapsed' => false,
        'collapse' => true,
        'add' => false,
        'edit' => false,
        'templateFile' => 'patient/card/card_base.html.twig',
        'templateVariables' => [
            'card_body_html' => $this->getCardBodyHtml(),
        ],
    ]);

    $event->addCard($card);
    return $event;
}

private function getCardBodyHtml(): string
{
    $pid = $_SESSION['pid'] ?? '';
    $webroot = $GLOBALS['webroot'] ?? '';
    $csrfToken = \OpenEMR\Common\Csrf\CsrfUtils::collectCsrfToken();

    return <<<HTML
    <div id="ai-assistant-container" style="padding: 8px;">
        <div id="ai-chat-messages" style="height: 300px; overflow-y: auto; border: 1px solid #ddd; border-radius: 4px; padding: 10px; margin-bottom: 8px; background: #fafafa;">
            <p style="color: #888; font-style: italic;">Ask a question about this patient's medications, allergies, or conditions.</p>
        </div>
        <div style="display: flex; gap: 8px;">
            <input type="text" id="ai-chat-input" class="form-control" placeholder="e.g. Review this patient's medication safety" />
            <button id="ai-chat-send" class="btn btn-primary btn-sm" style="white-space: nowrap;">Send</button>
        </div>
    </div>
    <input type="hidden" id="ai-csrf-token" value="{$csrfToken}" />
    <input type="hidden" id="ai-patient-pid" value="{$pid}" />
    <input type="hidden" id="ai-webroot" value="{$webroot}" />
    HTML;
}
```

**Note:** We're injecting raw HTML via `card_body_html` template variable. The `card_base.html.twig` template has a `{% block content %}{% endblock %}` block — we need to check if it renders arbitrary template variables. If not, we'll use `RenderEvent` to inject content instead. **This is a key thing to verify during implementation.**

**Alternative approach if card_base.html.twig doesn't render arbitrary HTML:** Use `RenderEvent::EVENT_SECTION_LIST_RENDER_AFTER` to append a full HTML block after the card sections, or create a simple custom template file.

**Test:**
1. Navigate to a patient → Patient Summary
2. AI Assistant card should show:
   - A grey message area with italic placeholder text
   - A text input + "Send" button
3. Nothing happens when you click Send (no JS yet) — that's expected

---

## Step 5: AJAX Endpoint (Hardcoded Response)

**Goal:** A PHP endpoint that returns a JSON response. No Python agent connection yet.

**Create `public/ajax.php`:**
```php
<?php
require_once dirname(__FILE__, 5) . '/globals.php';

use OpenEMR\Common\Csrf\CsrfUtils;

header('Content-Type: application/json');

// Verify CSRF
$csrfToken = $_POST['csrf_token_form'] ?? '';
if (!CsrfUtils::verifyCsrfToken($csrfToken)) {
    http_response_code(403);
    echo json_encode(['success' => false, 'error' => 'CSRF verification failed']);
    exit;
}

$action = $_POST['action'] ?? '';
$pid = $_SESSION['pid'] ?? '';

if ($action === 'chat') {
    $message = $_POST['message'] ?? '';
    // Hardcoded response for testing
    echo json_encode([
        'success' => true,
        'response' => "Echo: You asked about patient {$pid}: \"{$message}\". (Hardcoded — agent not connected yet.)"
    ]);
    exit;
}

http_response_code(400);
echo json_encode(['success' => false, 'error' => 'Unknown action']);
exit;
```

**Test:**
```bash
# From inside the OpenEMR container or via curl against localhost:9300
# (You'll need a valid CSRF token and session — easiest to test via Step 6's JS)
```

---

## Step 6: Wire Up Chat JavaScript

**Goal:** Typing a message and clicking Send shows the hardcoded response in the chat area.

**Create `public/assets/js/chat.js`:**
```javascript
(function () {
    'use strict';

    const Chat = {
        elements: {},

        init: function () {
            this.elements.container = document.getElementById('ai-chat-messages');
            this.elements.input = document.getElementById('ai-chat-input');
            this.elements.sendBtn = document.getElementById('ai-chat-send');
            this.elements.csrf = document.getElementById('ai-csrf-token');
            this.elements.pid = document.getElementById('ai-patient-pid');
            this.elements.webroot = document.getElementById('ai-webroot');

            if (!this.elements.container) return;

            this.ajaxUrl = this.elements.webroot.value
                + '/interface/modules/custom_modules/oe-module-ai-assistant/public/ajax.php';

            this.bindEvents();
        },

        bindEvents: function () {
            this.elements.sendBtn.addEventListener('click', () => this.sendMessage());
            this.elements.input.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    this.sendMessage();
                }
            });
        },

        sendMessage: function () {
            const message = this.elements.input.value.trim();
            if (!message) return;

            this.appendMessage('user', message);
            this.elements.input.value = '';
            this.elements.sendBtn.disabled = true;
            this.appendMessage('assistant', '...', 'ai-loading-msg');

            top.restoreSession();

            const formData = new FormData();
            formData.append('action', 'chat');
            formData.append('message', message);
            formData.append('csrf_token_form', this.elements.csrf.value);

            fetch(this.ajaxUrl, { method: 'POST', body: formData })
                .then(r => r.json())
                .then(data => {
                    const loader = document.getElementById('ai-loading-msg');
                    if (loader) loader.remove();

                    if (data.success) {
                        this.appendMessage('assistant', data.response);
                    } else {
                        this.appendMessage('error', data.error || 'Unknown error');
                    }
                })
                .catch(err => {
                    const loader = document.getElementById('ai-loading-msg');
                    if (loader) loader.remove();
                    this.appendMessage('error', 'Network error: ' + err.message);
                })
                .finally(() => {
                    this.elements.sendBtn.disabled = false;
                    this.elements.input.focus();
                });
        },

        appendMessage: function (role, text, id) {
            // Remove placeholder on first real message
            const placeholder = this.elements.container.querySelector('p[style*="italic"]');
            if (placeholder) placeholder.remove();

            const div = document.createElement('div');
            div.style.marginBottom = '8px';
            div.style.padding = '8px 12px';
            div.style.borderRadius = '6px';
            if (id) div.id = id;

            if (role === 'user') {
                div.style.background = '#e3f2fd';
                div.style.textAlign = 'right';
                div.textContent = text;
            } else if (role === 'assistant') {
                div.style.background = '#f5f5f5';
                div.innerHTML = text;  // Allow markdown-rendered HTML later
            } else {
                div.style.background = '#ffebee';
                div.style.color = '#c62828';
                div.textContent = text;
            }

            this.elements.container.appendChild(div);
            this.elements.container.scrollTop = this.elements.container.scrollHeight;
        }
    };

    // Initialize when DOM is ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', () => Chat.init());
    } else {
        Chat.init();
    }
})();
```

**Add script tag to `getCardBodyHtml()` in Bootstrap.php** (append before the closing `HTML`):
```html
<script src="{$webroot}/interface/modules/custom_modules/oe-module-ai-assistant/public/assets/js/chat.js"></script>
```

**Test:**
1. Navigate to a patient → Patient Summary → AI Assistant card
2. Type "What medications is this patient on?" → click Send (or press Enter)
3. Should see your message in a blue bubble (right-aligned)
4. Should see "..." loading indicator briefly
5. Should see hardcoded echo response in a grey bubble
6. Try sending multiple messages — all should appear in order
7. Try pressing Enter — should send (not newline)

---

## Step 7: Connect to Python Agent

**Goal:** Replace the hardcoded response with a real call to the Python AI agent.

**Edit `public/ajax.php`** — add HTTP call to agent:

```php
if ($action === 'chat') {
    $message = $_POST['message'] ?? '';
    $agentUrl = $GLOBALS['oe_ai_agent_url'] ?? 'http://ai-agent:8000';

    // Get patient UUID from PID
    $patientUuid = sqlQuery("SELECT uuid FROM patient_data WHERE pid = ?", [$pid])['uuid'] ?? '';
    // OpenEMR stores UUIDs as binary — convert to string
    $patientUuidStr = $patientUuid ? UuidRegistry::uuidToString($patientUuid) : '';

    $ch = curl_init($agentUrl . '/api/chat');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode([
            'patient_id' => $patientUuidStr,
            'message' => $message,
            'session_id' => session_id(),
        ]),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 60,
        CURLOPT_SSL_VERIFYPEER => false,
    ]);
    $result = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $error = curl_error($ch);
    curl_close($ch);

    if ($error) {
        echo json_encode(['success' => false, 'error' => "Agent unreachable: {$error}"]);
        exit;
    }

    $data = json_decode($result, true);
    echo json_encode([
        'success' => $httpCode === 200,
        'response' => $data['response'] ?? 'No response from agent',
    ]);
    exit;
}
```

**Update `docker-compose.yml`** (or override) to ensure ai-agent service is on the same Docker network as OpenEMR.

**Test:**
1. Ensure `ai-agent` Docker container is running
2. Navigate to patient → AI Assistant card
3. Type "What medications is this patient taking?"
4. Should see real AI agent response with medication list
5. Try "Review this patient's medication safety" — should get full safety review
6. Try with a patient who has no data — should get graceful response

---

## Step 8: Module Configuration Page

**Goal:** Admin can configure the agent URL and API settings via the module config UI.

**Edit `moduleConfig.php`** — add a form for settings:

```php
<?php
require_once dirname(__FILE__, 4) . '/globals.php';

use OpenEMR\Core\ModulesClassLoader;
use OpenEMR\Common\Csrf\CsrfUtils;

$classLoader = new ModulesClassLoader($GLOBALS['fileroot']);
$classLoader->registerNamespaceIfNotExists(
    "OpenEMR\\Modules\\AiAssistant\\",
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);

$module_config = 1;

// Handle save
if ($_SERVER['REQUEST_METHOD'] === 'POST' && CsrfUtils::verifyCsrfToken($_POST['csrf_token_form'] ?? '')) {
    sqlStatement("DELETE FROM `globals` WHERE `gl_name` = 'oe_ai_agent_url'");
    sqlStatement("INSERT INTO `globals` (`gl_name`, `gl_value`) VALUES (?, ?)",
        ['oe_ai_agent_url', $_POST['agent_url'] ?? 'http://ai-agent:8000']);
    $saved = true;
}

$currentUrl = $GLOBALS['oe_ai_agent_url'] ?? 'http://ai-agent:8000';
$csrf = CsrfUtils::collectCsrfToken();
?>
<h3>AI Assistant Configuration</h3>
<?php if (!empty($saved)) : ?>
    <div class="alert alert-success">Settings saved.</div>
<?php endif; ?>
<form method="POST">
    <input type="hidden" name="csrf_token_form" value="<?php echo attr($csrf); ?>" />
    <div class="form-group">
        <label for="agent_url">AI Agent URL</label>
        <input type="text" class="form-control" name="agent_url" id="agent_url"
               value="<?php echo attr($currentUrl); ?>" />
        <small class="form-text text-muted">URL of the Python AI agent (e.g., http://ai-agent:8000)</small>
    </div>
    <button type="submit" class="btn btn-primary">Save</button>
</form>
<?php exit; ?>
```

**Test:**
1. Admin → Modules → click config gear for AI Assistant
2. Should see form with "AI Agent URL" field (default: `http://ai-agent:8000`)
3. Change URL → click Save → should show "Settings saved."
4. Reload config page → value should persist
5. Change to a bad URL → chat should show "Agent unreachable" error
6. Fix URL → chat should work again

---

## Step 9: Global Settings via Event System

**Goal:** Register the agent URL as a proper OpenEMR global setting (shows in Admin → Globals).

**Edit `src/Bootstrap.php`** — add globals event:

```php
use OpenEMR\Events\Globals\GlobalsInitializedEvent;

public function subscribeToEvents(): void
{
    $this->eventDispatcher->addListener(MenuEvent::MENU_UPDATE, $this->addMenuItem(...));
    $this->eventDispatcher->addListener(SectionEvent::EVENT_HANDLE, $this->addAiCard(...));
    $this->eventDispatcher->addListener(GlobalsInitializedEvent::EVENT_HANDLE, $this->addGlobalSettings(...));
}

public function addGlobalSettings(GlobalsInitializedEvent $event): void
{
    $service = $event->getGlobalsService();
    $service->addUserSpecificTab("AI Assistant");
    $setting = [
        'oe_ai_agent_url' => [
            xl('AI Agent Service URL'),
            'text',
            'http://ai-agent:8000',
            xl('URL of the Python AI agent service')
        ],
    ];
    $service->appendToSection("AI Assistant", $setting);
}
```

**Test:**
1. Admin → Globals → look for "AI Assistant" tab
2. Should show "AI Agent Service URL" field
3. Change value → Save → should persist
4. Chat should use the new URL

---

## Step 10: Polish and Error States

**Goal:** Handle loading states, errors, and empty states gracefully.

**Improvements to `chat.js`:**
- Show spinner during agent response
- Display "Agent unavailable" with retry button on connection failure
- Auto-focus input after response
- Scroll to latest message smoothly

**Improvements to `ajax.php`:**
- Return structured error messages
- Handle agent timeout (>60s) gracefully
- Log errors to OpenEMR's error log

**Test:**
1. Stop the ai-agent container → send message → should see friendly error
2. Start container → retry → should work
3. Send very long message → should handle gracefully
4. Rapid-fire multiple messages → should queue properly

---

## Summary: Files Created

```
oe-module-ai-assistant/
├── openemr.bootstrap.php        # Step 1
├── ModuleManagerListener.php    # Step 1
├── moduleConfig.php             # Step 1 (basic), Step 8 (full)
├── composer.json                # Step 1
├── version.php                  # Step 1
├── src/
│   └── Bootstrap.php            # Step 1 (skeleton) → Step 2 (menu) → Step 3 (card) → Step 4 (HTML) → Step 9 (globals)
├── public/
│   ├── index.php                # Step 2
│   ├── ajax.php                 # Step 5 (hardcoded) → Step 7 (agent)
│   └── assets/
│       └── js/
│           └── chat.js          # Step 6 → Step 10 (polish)
└── sql/
    └── install.sql              # (Future: conversation history)
```

## Verification Checklist

After each step, verify the previous steps still work:

- [ ] Step 0: Module directory visible inside container
- [ ] Step 1: Module registers, installs, enables in Admin → Modules
- [ ] Step 2: Menu item appears under Patient menu
- [ ] Step 3: Empty card appears on patient summary page
- [ ] Step 4: Card shows chat input and send button
- [ ] Step 5: AJAX endpoint returns JSON
- [ ] Step 6: Sending a message shows echo response in chat
- [ ] Step 7: Real AI agent responses appear in chat
- [ ] Step 8: Module config page saves/loads agent URL
- [ ] Step 9: Agent URL appears in Admin → Globals
- [ ] Step 10: Error states handled gracefully
