<?php

/**
 * AI Assistant Module Bootstrap
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

namespace OpenEMR\Modules\AiAssistant;

use OpenEMR\Events\Core\TwigEnvironmentEvent;
use OpenEMR\Events\Globals\GlobalsInitializedEvent;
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
        $this->eventDispatcher->addListener(PatientMenuEvent::MENU_UPDATE, $this->addPatientTab(...));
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

    public function addPatientTab(PatientMenuEvent $event): PatientMenuEvent
    {
        $menu = $event->getMenu();

        $tab = new \stdClass();
        $tab->label = xlt("AI Assistant");
        $tab->menu_id = "ai_agent";
        $tab->target = "main";
        $tab->on_click = "top.restoreSession()";
        $tab->url = $GLOBALS['webroot'] . self::MODULE_PATH . "/public/ai_agent.php";
        $tab->pid = "false";
        $tab->children = [];
        $tab->requirement = 0;

        $menu[] = $tab;

        $event->setMenu($menu);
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

}
