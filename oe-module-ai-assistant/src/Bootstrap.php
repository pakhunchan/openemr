<?php

/**
 * AI Assistant Module Bootstrap
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

namespace OpenEMR\Modules\AiAssistant;

use OpenEMR\Common\Csrf\CsrfUtils;
use OpenEMR\Events\Core\TwigEnvironmentEvent;
use OpenEMR\Events\Globals\GlobalsInitializedEvent;
use OpenEMR\Events\Patient\Summary\Card\CardModel;
use OpenEMR\Events\Patient\Summary\Card\SectionEvent;
use OpenEMR\Menu\MenuEvent;
use OpenEMR\Menu\PatientMenuEvent;
use Symfony\Component\EventDispatcher\EventDispatcherInterface;
use Twig\Loader\FilesystemLoader;

class Bootstrap
{
    private const MODULE_PATH = '/interface/modules/custom_modules/oe-module-ai-assistant';

    public function __construct(
        private readonly EventDispatcherInterface $eventDispatcher
    ) {
    }

    public function subscribeToEvents(): void
    {
        $this->eventDispatcher->addListener(MenuEvent::MENU_UPDATE, $this->addMenuItem(...));
        $this->eventDispatcher->addListener(PatientMenuEvent::MENU_UPDATE, $this->addPatientTab(...));
        $this->eventDispatcher->addListener(SectionEvent::EVENT_HANDLE, $this->addAiCard(...));
        $this->eventDispatcher->addListener(GlobalsInitializedEvent::EVENT_HANDLE, $this->addGlobalSettings(...));
        $this->eventDispatcher->addListener(TwigEnvironmentEvent::EVENT_CREATED, $this->registerTemplates(...));
    }

    public function registerTemplates(TwigEnvironmentEvent $event): void
    {
        $loader = $event->getTwigEnvironment()->getLoader();
        if ($loader instanceof FilesystemLoader) {
            $loader->prependPath(dirname(__DIR__) . DIRECTORY_SEPARATOR . 'templates');
        }
    }

    public function addMenuItem(MenuEvent $event): MenuEvent
    {
        $menu = $event->getMenu();
        foreach ($menu as $item) {
            if ($item->menu_id === 'patimg') {
                $menuItem = new \stdClass();
                $menuItem->requirement = 0;
                $menuItem->target = 'pat0';
                $menuItem->menu_id = 'ai_assistant';
                $menuItem->label = xlt("AI Assistant");
                $menuItem->url = self::MODULE_PATH . "/public/index.php";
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

    public function addPatientTab(PatientMenuEvent $event): PatientMenuEvent
    {
        $menu = $event->getMenu();

        $tab = new \stdClass();
        $tab->label = xlt("AI Agent");
        $tab->menu_id = "ai_agent";
        $tab->target = "main";
        $tab->on_click = "top.restoreSession()";
        $tab->url = $GLOBALS['webroot'] . self::MODULE_PATH . "/public/ai_agent.php";
        $tab->pid = "false";
        $tab->children = [];
        $tab->requirement = 0;

        $menu[] = $tab;

        $tab2 = new \stdClass();
        $tab2->label = xlt("UI Showcase");
        $tab2->menu_id = "ui_showcase";
        $tab2->target = "main";
        $tab2->on_click = "top.restoreSession()";
        $tab2->url = $GLOBALS['webroot'] . self::MODULE_PATH . "/public/ui_showcase.php";
        $tab2->pid = "false";
        $tab2->children = [];
        $tab2->requirement = 0;
        $menu[] = $tab2;

        $tab3 = new \stdClass();
        $tab3->label = xlt("AI Summary");
        $tab3->menu_id = "ai_summary";
        $tab3->target = "main";
        $tab3->on_click = "top.restoreSession()";
        $tab3->url = $GLOBALS['webroot'] . self::MODULE_PATH . "/public/ai_summary.php";
        $tab3->pid = "false";
        $tab3->children = [];
        $tab3->requirement = 0;
        $menu[] = $tab3;

        $event->setMenu($menu);
        return $event;
    }

    public function addAiCard(SectionEvent $event): SectionEvent
    {
        if ($event->getSection() !== 'secondary') {
            return $event;
        }

        $card = new CardModel([
            'title' => xl('AI Assistant'),
            'identifier' => 'ai_assistant',
            'acl' => ['patients', 'demo'],
            'initiallyCollapsed' => false,
            'collapse' => true,
            'add' => false,
            'edit' => false,
            'templateFile' => 'ai_assistant/card.html.twig',
            'templateVariables' => [
                'card_body_html' => $this->getCardBodyHtml(),
            ],
        ]);

        $event->addCard($card);
        return $event;
    }

    public function addGlobalSettings(GlobalsInitializedEvent $event): void
    {
        $service = $event->getGlobalsService();
        $service->addUserSpecificTab("AI Assistant");
        $setting = [
            'oe_ai_agent_url' => [
                xl('AI Agent Service URL'),
                'text',
                'http://host.docker.internal:8000',
                xl('URL of the Python AI agent service'),
            ],
        ];
        $service->appendToSection("AI Assistant", $setting);
    }

    private function getCardBodyHtml(): string
    {
        $pid = $_SESSION['pid'] ?? '';
        $webroot = $GLOBALS['webroot'] ?? '';
        $csrfToken = CsrfUtils::collectCsrfToken();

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
        <script src="{$webroot}/interface/modules/custom_modules/oe-module-ai-assistant/public/assets/js/chat.js?v=2"></script>
        HTML;
    }
}
